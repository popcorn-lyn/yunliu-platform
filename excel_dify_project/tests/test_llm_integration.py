"""LLM 接入相关测试（全部 mock，不触外网）。

覆盖：
1. analyze/notice 不再同步调润色：不含 polished 字段；consult 行为=原确定性逻辑。
2. 润色已迁到按需端点 /brief/polish 与 /notice/polish（polish_text 被 monkeypatch）：
   - mock 返回润色文本时 /brief/polish 返回 polished 且 review 数字一致；
   - fragment 被篡改 → review fail/high/needs_revision；
   - LLM 禁用时两个端点返回 status=unavailable、polished=""。
3. /consult/import 上传一个小 txt 后 chunk_count>0。
"""

from io import BytesIO
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import zhifutong.app as app_module
from zhifutong import consult, security
from zhifutong.app import app


def make_workbook_bytes() -> bytes:
    workbook = pd.DataFrame(
        [
            {"学院": "合成学院A", "培养层次": "本科生毕业", "就业去向": "签就业协议形式就业"},
            {"学院": "合成学院A", "培养层次": "本科生毕业", "就业去向": "待就业"},
            {"学院": "合成学院B", "培养层次": "硕士研究生", "就业去向": "录取研究生"},
        ]
    )
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        workbook.to_excel(writer, index=False)
    buffer.seek(0)
    return buffer.read()


def _cleanup_generated(payload, output_dir: Path):
    for key in ("output_filename", "brief_filename"):
        name = payload.get(key)
        if name:
            path = output_dir / name
            if path.exists():
                path.unlink()
    app_module.GENERATED_FILES.clear()


# ---------------------------------------------------------------------------
# 1. analyze/notice 恢复快速：不再同步调润色，响应中不含 polished 字段
# ---------------------------------------------------------------------------

def test_analyze_keeps_deterministic_and_drops_polished_fields():
    app_module.GENERATED_FILES.clear()
    client = TestClient(app)
    response = client.post(
        "/excel/analyze",
        files={
            "excel_file": (
                "demo.xlsx",
                BytesIO(make_workbook_bytes()),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )

    assert response.status_code == 200
    payload = response.json()
    try:
        # 既有字段保持
        assert payload["status"] == "success"
        assert payload["brief_text"]
        assert payload["llm_brief_prompt"]
        assert payload["brief_expected_fragments"]
        assert payload["brief_quality_checks"]
        assert payload["brief_review_summary"]
        # 润色已迁出 -> analyze 不再返回 polished 字段
        assert "brief_polished" not in payload
        assert "brief_polished_review" not in payload
    finally:
        _cleanup_generated(payload, app_module.settings.output_dir)


def test_notice_keeps_text_and_drops_polished_field():
    client = TestClient(app)
    response = client.post(
        "/notice/generate",
        json={"topic": "就业数据报送", "audience": "各学院", "deadline": "6月20日", "notice_type": "催报通知"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "success"
    assert payload["notice_text"]
    assert payload["llm_prompt"]
    # 润色已迁出 -> notice/generate 不再返回 polished 字段
    assert "notice_polished" not in payload


def test_consult_when_llm_disabled_keeps_original_answer_and_empty_answer_llm(monkeypatch):
    monkeypatch.setattr(
        consult,
        "load_consult_knowledge",
        lambda: [
            {
                "source": "三方协议办理.docx",
                "section": "三方协议盖章流程",
                "content": "学生完成网签后，下载三方协议。学院审核无误后盖章，再到学生服务大厅办理学校盖章。",
            }
        ],
    )
    client = TestClient(app)

    response = client.post("/consult/ask", json={"question": "三方协议怎么盖章？"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "success"
    # 原 answer 兼容保留
    assert "三方协议办理.docx / 三方协议盖章流程" in payload["answer"]
    # 新增 answer_llm：LLM 关闭 -> 空串
    assert payload["answer_llm"] == ""
    # 关键词兜底
    assert payload["retrieval_mode"] == "keyword"


def test_consult_not_found_still_routes_to_human_with_new_fields(monkeypatch):
    monkeypatch.setattr(
        consult,
        "load_consult_knowledge",
        lambda: [
            {
                "source": "就业手续.docx",
                "section": "网签办理",
                "content": "网签完成后，学生应在就业网确认单位信息。",
            }
        ],
    )
    client = TestClient(app)

    response = client.post("/consult/ask", json={"question": "校园卡丢了在哪里补办？"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "not_found"
    assert payload["handoff_required"] is True
    assert payload["answer_llm"] == ""


# ---------------------------------------------------------------------------
# 2. 润色迁到按需端点 /brief/polish 与 /notice/polish
# ---------------------------------------------------------------------------

def _analyze_for_polish_inputs(client) -> dict:
    """跑一次 analyze 拿到前端会透传给 /brief/polish 的 prompt 与 expected_fragments。"""

    response = client.post(
        "/excel/analyze",
        files={
            "excel_file": (
                "demo.xlsx",
                BytesIO(make_workbook_bytes()),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert response.status_code == 200
    payload = response.json()
    _cleanup_generated(payload, app_module.settings.output_dir)
    return payload


def test_brief_polish_returns_polished_and_consistent_review(monkeypatch):
    app_module.GENERATED_FILES.clear()
    client = TestClient(app)
    analyze_payload = _analyze_for_polish_inputs(client)

    captured = {}

    def fake_polish(prompt: str):
        # 记录传入的 prompt（应为已脱敏文本）。
        captured["prompt"] = prompt
        # 真实润色应只输出简报正文；这里取 prompt 中"简报初稿："之后的正文并加前缀，
        # 既保留全部关键数字片段，又不带入指令里的"去年同期"等禁用词 -> 复核应全通过。
        body = prompt.split("简报初稿：", 1)[-1].strip()
        return "【润色稿】\n" + body

    monkeypatch.setattr(app_module, "polish_text", fake_polish)

    response = client.post(
        "/brief/polish",
        json={
            "prompt": analyze_payload["llm_brief_prompt"],
            "expected_fragments": analyze_payload["brief_expected_fragments"],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert "prompt" in captured  # polish 确实被调用
    assert payload["status"] == "success"
    assert payload["polished"].startswith("【润色稿】")
    review = payload["review"]
    # 关键数字一致：数字一致性检查无 fail
    assert review["failed"] == 0
    assert review["needs_revision"] is False
    numeric_fail = [
        item for item in review["quality_checks"]
        if item["check"] == "数字一致性" and item["status"] == "fail"
    ]
    assert numeric_fail == []
    assert review["checked"] == len(review["quality_checks"])


def test_brief_polish_flags_tampered_number(monkeypatch):
    """若润色稿篡改了关键数字，复核应标记为需修订（验证复核真的在查数字）。"""

    app_module.GENERATED_FILES.clear()
    client = TestClient(app)
    analyze_payload = _analyze_for_polish_inputs(client)

    def tampering_polish(prompt: str):
        # 取简报正文并把总人数 3 改成 9，制造数字不一致。
        body = prompt.split("简报初稿：", 1)[-1].strip()
        return body.replace("共3人", "共9人")

    monkeypatch.setattr(app_module, "polish_text", tampering_polish)

    response = client.post(
        "/brief/polish",
        json={
            "prompt": analyze_payload["llm_brief_prompt"],
            "expected_fragments": analyze_payload["brief_expected_fragments"],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "success"
    review = payload["review"]
    assert review["needs_revision"] is True
    total_check = next(
        item for item in review["quality_checks"]
        if item["check"] == "数字一致性" and item["target"] == "毕业生总数"
    )
    assert total_check["status"] == "fail"
    assert total_check["severity"] == "high"


def test_brief_polish_unavailable_when_llm_disabled():
    """conftest 已强制 LLM 不可用 -> /brief/polish 返回 unavailable，不报错。"""

    client = TestClient(app)
    response = client.post(
        "/brief/polish",
        json={
            "prompt": "请润色：共3人，已落实2人。",
            "expected_fragments": [{"target": "毕业生总数", "fragment": "共3人"}],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "unavailable"
    assert payload["polished"] == ""
    assert payload["review"] is None


def test_notice_polish_returns_polished(monkeypatch):
    monkeypatch.setattr(app_module, "polish_text", lambda prompt: "【正式通知】已润色")
    client = TestClient(app)

    response = client.post(
        "/notice/polish",
        json={"prompt": "请将以下通知初稿润色：就业数据报送，截止6月20日。"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "success"
    assert payload["polished"] == "【正式通知】已润色"


def test_notice_polish_unavailable_when_llm_disabled():
    """conftest 已强制 LLM 不可用 -> /notice/polish 返回 unavailable，不报错。"""

    client = TestClient(app)
    response = client.post(
        "/notice/polish",
        json={"prompt": "请将以下通知初稿润色：就业数据报送，截止6月20日。"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "unavailable"
    assert payload["polished"] == ""


def test_consult_with_mocked_llm_appends_answer_llm(monkeypatch):
    monkeypatch.setattr(
        consult,
        "load_consult_knowledge",
        lambda: [
            {
                "source": "三方协议办理.docx",
                "section": "三方协议盖章流程",
                "content": "学生完成网签后，下载三方协议。学院审核无误后盖章，再到学生服务大厅办理学校盖章。",
            }
        ],
    )
    captured = {}

    def fake_answer(question, contexts):
        captured["question"] = question
        captured["contexts"] = contexts
        return "依据资料：先网签再到学生服务大厅盖章。引用：[1] 三方协议办理.docx/三方协议盖章流程"

    monkeypatch.setattr(consult, "answer_with_context", fake_answer)
    client = TestClient(app)

    response = client.post("/consult/ask", json={"question": "三方协议怎么盖章？"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["answer_llm"].startswith("依据资料")
    assert "引用：" in payload["answer_llm"]
    # 传入 answer_with_context 的 contexts 应来自命中片段
    assert captured["contexts"]
    assert any("三方协议办理.docx" in ctx for ctx in captured["contexts"])


# ---------------------------------------------------------------------------
# 3. /consult/import 上传小 txt，chunk_count>0
# ---------------------------------------------------------------------------

class ImportSettings:
    def __init__(self, root: Path):
        self.consult_dir = root / "咨询"
        self.consult_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir = root / "outputs"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.api_token = ""
        self.default_role = "consult_admin"
        self.trust_proxy_headers = False
        self.audit_log_enabled = True
        self.audit_log_file = root / "logs" / "audit.log"
        self.audit_retention_days = 30
        self.max_upload_size_mb = 20
        self.debug_errors = False

    @property
    def api_auth_enabled(self):
        return bool(self.api_token)

    @property
    def max_upload_size_bytes(self):
        return self.max_upload_size_mb * 1024 * 1024


def test_consult_import_saves_file_and_reports_chunk_count(tmp_path, monkeypatch):
    settings = ImportSettings(tmp_path)
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)
    monkeypatch.setattr(consult, "settings", settings)
    consult.clear_consult_cache()

    client = TestClient(app)
    content = (
        "# 校园卡补办\n"
        "1. 携带本人有效证件到一卡通中心提交补办申请。\n"
        "2. 缴纳工本费后领取新卡。\n\n"
        "问：校园卡丢了怎么办？\n"
        "答：可到一卡通中心挂失并补办。\n"
    ).encode("utf-8")

    response = client.post(
        "/consult/import",
        files={"file": ("校园卡补办.txt", BytesIO(content), "text/plain")},
        headers={"X-Zhifutong-Role": "consult_admin"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "success"
    assert payload["filename"] == "校园卡补办.txt"
    assert payload["chunk_count"] > 0

    # 文件确实落盘到咨询目录
    assert (settings.consult_dir / "校园卡补办.txt").exists()
    consult.clear_consult_cache()


def test_consult_import_rejects_unsupported_suffix(tmp_path, monkeypatch):
    settings = ImportSettings(tmp_path)
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)
    monkeypatch.setattr(consult, "settings", settings)

    client = TestClient(app)
    response = client.post(
        "/consult/import",
        files={"file": ("坏文件.xlsx", BytesIO(b"not allowed"), "application/octet-stream")},
        headers={"X-Zhifutong-Role": "consult_admin"},
    )

    assert response.status_code == 400
    assert response.json()["status"] == "error"


def test_consult_import_denies_non_manager_role_when_token_configured(tmp_path, monkeypatch):
    settings = ImportSettings(tmp_path)
    settings.api_token = "secret-token"
    settings.default_role = "employment_admin"
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)
    monkeypatch.setattr(consult, "settings", settings)

    client = TestClient(app)
    response = client.post(
        "/consult/import",
        files={"file": ("指南.txt", BytesIO("内容".encode("utf-8")), "text/plain")},
        headers={"Authorization": "Bearer secret-token", "X-Zhifutong-Role": "employment_admin"},
    )

    assert response.status_code == 403
