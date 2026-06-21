import json
import os
from io import BytesIO
from datetime import datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import load_workbook
import pandas as pd
import pytest

import zhifutong.app as app_module
from zhifutong import consult, security
from zhifutong.app import app
from zhifutong.employment import build_detail_export
from zhifutong.security import (
    PublicError,
    cleanup_expired_outputs,
    redact_dataframe,
    resolve_output_file,
    safe_error_response,
    sanitize_dataframe_for_excel,
)


SENSITIVE_VALUES = {
    "phone": "13800138000",
    "student_id": "202612345678",
    "id_card": "110105200001011234",
    "email": "student@example.edu.cn",
}


class DummySettings:
    def __init__(self, output_dir: Path):
        self.output_dir = output_dir
        self.api_token = ""
        self.output_ttl_hours = 24
        self.allow_historical_outputs = False
        self.export_raw_detail = False
        self.max_upload_size_mb = 20
        self.debug_errors = False
        self.default_role = "employment_admin"
        self.audit_log_enabled = True
        self.audit_log_file = output_dir / "logs" / "audit.log"
        self.audit_retention_days = 30

    @property
    def api_auth_enabled(self):
        return bool(self.api_token)

    @property
    def max_upload_size_bytes(self):
        return self.max_upload_size_mb * 1024 * 1024


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def latest_audit_event(path: Path, event: str) -> dict:
    records = [record for record in read_jsonl(path) if record["event"] == event]
    assert records
    return records[-1]


def assert_prompt_redacted(prompt: str, redaction: dict):
    for raw_value in SENSITIVE_VALUES.values():
        assert raw_value not in prompt

    expected_fields = set(SENSITIVE_VALUES)
    assert redaction["contains_sensitive_data"] is True
    assert redaction["action"] == "redacted"
    assert expected_fields <= set(redaction["redacted_fields"])
    assert expected_fields <= set(redaction["types"])


def workbook_text(path: Path) -> str:
    workbook = load_workbook(path, read_only=True, data_only=True)
    values: list[str] = []
    try:
        for worksheet in workbook.worksheets:
            values.append(worksheet.title)
            for row in worksheet.iter_rows(values_only=True):
                for value in row:
                    if value is not None:
                        values.append(str(value))
    finally:
        workbook.close()
    return "\n".join(values)


def test_resolve_output_file_rejects_historical_download_by_default(tmp_path, monkeypatch):
    historical_file = tmp_path / "毕业去向正式统计_20260101_000000_history.xlsx"
    historical_file.write_bytes(b"not a real workbook")
    monkeypatch.setattr(security, "settings", DummySettings(tmp_path))

    with pytest.raises(PublicError, match="本次服务会话") as exc_info:
        resolve_output_file(historical_file.name, allowed_names=set(), allow_historical=False)
    assert exc_info.value.error_code == "OUTPUT_FILE_FORBIDDEN"
    assert exc_info.value.status_code == 403


def test_resolve_output_file_rejects_illegal_suffix(tmp_path, monkeypatch):
    unsafe_file = tmp_path / "毕业去向正式统计_20260101_000000_history.pdf"
    unsafe_file.write_bytes(b"not public")
    monkeypatch.setattr(security, "settings", DummySettings(tmp_path))

    with pytest.raises(PublicError, match="文件类型") as exc_info:
        resolve_output_file(unsafe_file.name, allowed_names={unsafe_file.name}, allow_historical=False)
    assert exc_info.value.error_code == "OUTPUT_UNSUPPORTED_FILE_TYPE"
    assert exc_info.value.status_code == 403


def test_consult_empty_question_returns_public_400():
    client = TestClient(app)

    response = client.post("/consult/ask", json={"question": "   "})

    assert response.status_code == 400
    assert response.json() == {
        "status": "error",
        "error_code": "CONSULT_EMPTY_QUESTION",
        "message": "请先输入学生问题。",
    }


def test_download_missing_historical_output_returns_stable_error_code(tmp_path, monkeypatch):
    settings = DummySettings(tmp_path)
    settings.allow_historical_outputs = True
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)
    app_module.GENERATED_FILES.clear()
    client = TestClient(app)

    response = client.get("/download/missing.xlsx")

    assert response.status_code == 404
    assert response.json() == {
        "status": "error",
        "error_code": "OUTPUT_FILE_NOT_FOUND",
        "message": "文件不存在或已被清理。",
    }


def test_safe_error_response_hides_traceback_by_default(tmp_path, monkeypatch):
    settings = DummySettings(tmp_path)
    settings.debug_errors = False
    monkeypatch.setattr(security, "settings", settings)
    traceback_detail = "Traceback (most recent call last):\nRuntimeError: sensitive internals"

    response = safe_error_response(RuntimeError("sensitive internals"), traceback_detail)

    payload = json.loads(response.body.decode("utf-8"))
    assert payload == {
        "status": "error",
        "message": "服务处理失败，请检查上传内容或稍后重试。",
    }
    assert "Traceback" not in response.body.decode("utf-8")


def test_safe_error_response_only_returns_traceback_when_debug_enabled(tmp_path, monkeypatch):
    settings = DummySettings(tmp_path)
    settings.debug_errors = True
    monkeypatch.setattr(security, "settings", settings)
    traceback_detail = "Traceback (most recent call last):\nRuntimeError: local debug detail"

    response = safe_error_response(RuntimeError("local debug detail"), traceback_detail)

    payload = json.loads(response.body.decode("utf-8"))
    assert payload["message"] == "服务处理失败，请检查上传内容或稍后重试。"
    assert payload["error_detail"] == traceback_detail


def test_notice_llm_prompt_is_redacted_before_external_model(tmp_path, monkeypatch):
    settings = DummySettings(tmp_path)
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)
    client = TestClient(app)
    sensitive_text = (
        f"学生张三手机号{SENSITIVE_VALUES['phone']}、学号{SENSITIVE_VALUES['student_id']}、"
        f"身份证{SENSITIVE_VALUES['id_card']}、邮箱{SENSITIVE_VALUES['email']}推荐表补办"
    )

    response = client.post(
        "/notice/generate",
        json={
            "topic": sensitive_text,
            "audience": "各学院",
            "deadline": "6月20日",
            "notice_type": "核查通知",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert_prompt_redacted(payload["llm_prompt"], payload["llm_prompt_redaction"])
    assert "138****8000" in payload["llm_prompt"]
    audit_record = latest_audit_event(settings.audit_log_file, "notice.generate")
    audit_types = set(audit_record["metadata"]["llm_prompt_redaction"]["types"])
    assert set(SENSITIVE_VALUES) <= audit_types


def test_brief_llm_prompt_is_redacted_before_external_model(tmp_path, monkeypatch):
    settings = DummySettings(tmp_path)
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)
    app_module.GENERATED_FILES.clear()
    sensitive_college = (
        f"敏感学院-手机号{SENSITIVE_VALUES['phone']}-学号{SENSITIVE_VALUES['student_id']}"
        f"-身份证{SENSITIVE_VALUES['id_card']}-邮箱{SENSITIVE_VALUES['email']}"
    )
    workbook = pd.DataFrame(
        [
            {
                "学院": sensitive_college,
                "培养层次": "本科生毕业",
                "就业去向": "待就业",
            }
        ]
    )
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        workbook.to_excel(writer, index=False)
    buffer.seek(0)

    client = TestClient(app)
    response = client.post(
        "/excel/analyze",
        files={
            "excel_file": (
                "sensitive-college.xlsx",
                buffer,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )

    assert response.status_code == 200
    payload = response.json()
    output_path = settings.output_dir / payload["output_filename"]
    brief_path = settings.output_dir / payload["brief_filename"]
    try:
        assert_prompt_redacted(
            payload["llm_brief_prompt"],
            payload["llm_brief_prompt_redaction"],
        )
        assert "138****8000" in payload["llm_brief_prompt"]
        audit_record = latest_audit_event(settings.audit_log_file, "excel.analyze.success")
        audit_types = set(audit_record["metadata"]["llm_prompt_redaction"]["types"])
        assert set(SENSITIVE_VALUES) <= audit_types
    finally:
        if output_path.exists():
            output_path.unlink()
        if brief_path.exists():
            brief_path.unlink()
        app_module.GENERATED_FILES.clear()


def test_excel_analyze_query_token_does_not_leak_into_download_urls(tmp_path, monkeypatch):
    settings = DummySettings(tmp_path)
    settings.api_token = "secret-token"
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)
    app_module.GENERATED_FILES.clear()
    workbook = pd.DataFrame(
        [
            {
                "学院": "合成学院",
                "培养层次": "本科生毕业",
                "就业去向": "签劳动合同形式就业",
            }
        ]
    )
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        workbook.to_excel(writer, index=False)
    buffer.seek(0)

    client = TestClient(app)
    response = client.post(
        "/excel/analyze?api_token=secret-token",
        files={
            "excel_file": (
                "employment.xlsx",
                buffer,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )

    assert response.status_code == 200
    payload = response.json()
    output_path = settings.output_dir / payload["output_filename"]
    brief_path = settings.output_dir / payload["brief_filename"]
    try:
        for key in ("download_url", "brief_download_url"):
            assert "api_token" not in payload[key]
            assert "secret-token" not in payload[key]
            assert "?" not in payload[key]
    finally:
        if output_path.exists():
            output_path.unlink()
        if brief_path.exists():
            brief_path.unlink()
        app_module.GENERATED_FILES.clear()


def test_excel_analyze_rejects_disguised_non_excel_upload(tmp_path, monkeypatch):
    settings = DummySettings(tmp_path)
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)
    client = TestClient(app)

    response = client.post(
        "/excel/analyze",
        files={
            "excel_file": (
                "fake.xlsx",
                BytesIO(b"not a real workbook"),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )

    assert response.status_code == 400
    payload = response.json()
    assert payload == {
        "status": "error",
        "error_code": "UPLOAD_INVALID_EXCEL_CONTENT",
        "message": "文件内容不是有效 Excel，请上传未损坏的 .xlsx 或 .xls 文件。",
    }
    audit_record = latest_audit_event(settings.audit_log_file, "excel.analyze.error")
    assert audit_record["metadata"]["error_type"] == "PublicError"
    assert audit_record["metadata"]["error_code"] == "UPLOAD_INVALID_EXCEL_CONTENT"
    assert "not a real workbook" not in json.dumps(audit_record, ensure_ascii=False)


def test_excel_analyze_missing_file_returns_stable_upload_error_code(tmp_path, monkeypatch):
    settings = DummySettings(tmp_path)
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)
    client = TestClient(app)

    response = client.post("/excel/analyze", data={})

    assert response.status_code == 400
    payload = response.json()
    assert payload["status"] == "error"
    assert payload["error_code"] == "UPLOAD_FILE_MISSING"
    assert "未收到上传文件" in payload["message"]
    audit_record = latest_audit_event(settings.audit_log_file, "excel.analyze.error")
    assert audit_record["metadata"]["error_code"] == "UPLOAD_FILE_MISSING"


def test_excel_analyze_oversized_file_returns_413_and_error_code(tmp_path, monkeypatch):
    settings = DummySettings(tmp_path)
    settings.max_upload_size_mb = 0
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)
    client = TestClient(app)

    response = client.post(
        "/excel/analyze",
        files={
            "excel_file": (
                "oversized.xlsx",
                BytesIO(b"PK\x03\x04oversized"),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )

    assert response.status_code == 413
    payload = response.json()
    assert payload == {
        "status": "error",
        "error_code": "UPLOAD_FILE_TOO_LARGE",
        "message": "上传文件过大，当前限制为 0 MB。",
    }
    audit_record = latest_audit_event(settings.audit_log_file, "excel.analyze.error")
    assert audit_record["metadata"]["error_code"] == "UPLOAD_FILE_TOO_LARGE"


def test_excel_analyze_response_and_default_workbook_do_not_expose_raw_student_rows(tmp_path, monkeypatch):
    settings = DummySettings(tmp_path)
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)
    app_module.GENERATED_FILES.clear()
    workbook = pd.DataFrame(
        [
            {
                "学院": "合成学院",
                "培养层次": "本科生毕业",
                "就业去向": "签劳动合同形式就业",
                "姓名": "测试学生",
                "学号": SENSITIVE_VALUES["student_id"],
                "手机号": SENSITIVE_VALUES["phone"],
                "身份证号": SENSITIVE_VALUES["id_card"],
                "邮箱": SENSITIVE_VALUES["email"],
                "家庭住址": "大连市凌工路2号测试楼",
            }
        ]
    )
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        workbook.to_excel(writer, index=False)
    buffer.seek(0)

    client = TestClient(app)
    response = client.post(
        "/excel/analyze",
        files={
            "excel_file": (
                "employment-sensitive-extra-columns.xlsx",
                buffer,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )

    assert response.status_code == 200
    payload = response.json()
    output_path = settings.output_dir / payload["output_filename"]
    brief_path = settings.output_dir / payload["brief_filename"]
    try:
        assert payload["raw_detail_exported"] is False
        assert "脱敏明细_含分类" in payload["sheets"]
        assert "原始明细_含分类" not in payload["sheets"]
        serialized_payload = json.dumps(payload, ensure_ascii=False)
        exported_text = workbook_text(output_path)

        for raw_value in [
            "测试学生",
            *SENSITIVE_VALUES.values(),
            "大连市凌工路2号测试楼",
        ]:
            assert raw_value not in serialized_payload
            assert raw_value not in exported_text
    finally:
        if output_path.exists():
            output_path.unlink()
        if brief_path.exists():
            brief_path.unlink()
        app_module.GENERATED_FILES.clear()


def test_consult_llm_prompt_is_redacted_before_external_model(tmp_path, monkeypatch):
    settings = DummySettings(tmp_path)
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)
    monkeypatch.setattr(
        consult,
        "load_consult_knowledge",
        lambda: [
            {
                "source": "推荐表补办.md",
                "section": "推荐表补办",
                "content": "推荐表遗失后，可在就业网提交补办申请，学院审核后按当前要求自助打印并办理盖章。",
            }
        ],
    )
    client = TestClient(app)

    question = (
        f"学生张三，手机号{SENSITIVE_VALUES['phone']}，学号{SENSITIVE_VALUES['student_id']}，"
        f"身份证号{SENSITIVE_VALUES['id_card']}，邮箱{SENSITIVE_VALUES['email']}，想问推荐表怎么补办。"
    )
    response = client.post("/consult/ask", json={"question": question})

    assert response.status_code == 200
    payload = response.json()
    assert_prompt_redacted(payload["llm_prompt"], payload["redaction"])
    assert "138****8000" in payload["llm_prompt"]
    audit_record = latest_audit_event(settings.audit_log_file, "consult.ask")
    audit_types = set(audit_record["metadata"]["redaction"]["types"])
    assert set(SENSITIVE_VALUES) <= audit_types


def test_sensitive_files_require_token_when_configured(tmp_path, monkeypatch):
    settings = DummySettings(tmp_path)
    settings.api_token = "secret-token"
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)

    client = TestClient(app)

    unauthorized = client.get("/files")
    authorized = client.get("/files", headers={"Authorization": "Bearer secret-token"})

    assert unauthorized.status_code == 401
    assert authorized.status_code == 200
    assert authorized.json()["scope"] == "current_session"


def test_files_query_token_does_not_leak_into_download_urls(tmp_path, monkeypatch):
    settings = DummySettings(tmp_path)
    settings.api_token = "secret-token"
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)
    app_module.GENERATED_FILES.clear()
    filename = "毕业去向正式统计_20260622_120000_safe.xlsx"
    (settings.output_dir / filename).write_bytes(b"PK\x03\x04xlsx")
    app_module.GENERATED_FILES[filename] = {
        "file_kind": "statistics_workbook",
        "created_by_role": "employment_admin",
        "resource_scope": "",
        "college_scope": (),
    }
    client = TestClient(app)

    response = client.get("/files?api_token=secret-token")

    try:
        assert response.status_code == 200
        files = response.json()["files"]
        assert len(files) == 1
        download_url = files[0]["download_url"]
        assert "api_token" not in download_url
        assert "secret-token" not in download_url
        assert "?" not in download_url
    finally:
        app_module.GENERATED_FILES.clear()


def test_platform_plugin_and_prompt_endpoints_require_token_when_configured(tmp_path, monkeypatch):
    settings = DummySettings(tmp_path)
    settings.api_token = "secret-token"
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)
    monkeypatch.setattr(
        consult,
        "load_consult_knowledge",
        lambda: [
            {
                "source": "推荐表补办.md",
                "section": "推荐表补办",
                "content": "推荐表遗失后，可在就业网提交补办申请，学院审核后按当前要求自助打印并办理盖章。",
            }
        ],
    )
    client = TestClient(app)
    headers = {"Authorization": "Bearer secret-token"}

    requests = [
        ("post", "/notice/generate", {"json": {"topic": "就业数据核查"}}),
        ("post", "/notice/review", {"json": {"notice_text": "关于就业数据核查的通知。"}}),
        ("post", "/consult/ask", {"json": {"question": "推荐表怎么补办？"}}),
        ("post", "/brief/review", {"json": {"brief_text": "本次统计共 1 人。", "expected_fragments": []}}),
        ("post", "/brief/polish", {"json": {"prompt": "请润色这份简报。", "expected_fragments": []}}),
        ("post", "/notice/polish", {"json": {"prompt": "请润色这份通知。"}}),
    ]

    for method, path, kwargs in requests:
        unauthorized = getattr(client, method)(path, **kwargs)
        authorized = getattr(client, method)(path, headers=headers, **kwargs)

        assert unauthorized.status_code == 401, path
        assert authorized.status_code == 200, path


def test_cleanup_expired_outputs_only_removes_old_public_outputs(tmp_path, monkeypatch):
    settings = DummySettings(tmp_path)
    settings.output_ttl_hours = 24
    monkeypatch.setattr(security, "settings", settings)

    now = datetime(2026, 6, 15, 12, 0, 0)
    old_file = tmp_path / "毕业去向正式统计_20260614_010000_old.xlsx"
    fresh_file = tmp_path / "毕业去向正式统计_20260615_110000_new.xlsx"
    private_file = tmp_path / "server.log"
    keep_file = tmp_path / ".gitkeep"

    for path in [old_file, fresh_file, private_file, keep_file]:
        path.write_text("demo", encoding="utf-8")

    old_time = (now - timedelta(hours=25)).timestamp()
    fresh_time = (now - timedelta(hours=1)).timestamp()
    os.utime(old_file, (old_time, old_time))
    os.utime(fresh_file, (fresh_time, fresh_time))
    os.utime(private_file, (old_time, old_time))
    os.utime(keep_file, (old_time, old_time))

    assert cleanup_expired_outputs(now=now) == 1
    assert not old_file.exists()
    assert fresh_file.exists()
    assert private_file.exists()
    assert keep_file.exists()


def test_redact_dataframe_masks_sensitive_fields_and_patterns():
    df = pd.DataFrame(
        [
            {
                "姓名": "测试学生",
                "手机号": "13800138000",
                "邮箱": "student@example.edu",
                "备注": "身份证 210102200001011234",
                "学院名称": "合成学院",
            }
        ]
    )

    redacted = redact_dataframe(df)

    assert redacted.loc[0, "手机号"] == "138****8000"
    assert redacted.loc[0, "邮箱"] == "st***@example.edu"
    assert redacted.loc[0, "备注"] == "身份证 2101**********1234"


def test_detail_export_defaults_to_minimal_redacted_columns():
    detail = pd.DataFrame(
        [
            {
                "姓名": "测试学生",
                "学号": "202600000001",
                "学院名称": "合成学院",
                "学历": "本科",
                "毕业去向简称": "签就业协议形式就业",
                "去向分类": "就业",
                "是否落实": "是",
            }
        ]
    )

    exported = build_detail_export(detail)

    assert list(exported.columns) == ["学院名称", "学历", "毕业去向简称", "去向分类", "是否落实"]
    assert "姓名" not in exported.columns
    assert "学号" not in exported.columns


def test_sanitize_dataframe_for_excel_escapes_formula_like_strings():
    df = pd.DataFrame(
        [
            {
                "学院名称": "=HYPERLINK(\"http://example.com\")",
                "毕业去向简称": "+SUM(1,1)",
                "学历": "-1+2",
                "备注": "@cmd",
                "人数": 3,
            }
        ]
    )

    sanitized = sanitize_dataframe_for_excel(df)

    assert sanitized.loc[0, "学院名称"].startswith("'=")
    assert sanitized.loc[0, "毕业去向简称"].startswith("'+")
    assert sanitized.loc[0, "学历"].startswith("'-")
    assert sanitized.loc[0, "备注"].startswith("'@")
    assert sanitized.loc[0, "人数"] == 3
