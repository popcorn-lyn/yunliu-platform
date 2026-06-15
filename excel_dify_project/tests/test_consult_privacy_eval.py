import importlib
import json
import re
from pathlib import Path

from fastapi.testclient import TestClient

from zhifutong import consult
from zhifutong.app import app


EVAL_SET_PATH = (
    Path(__file__).resolve().parents[1] / "sample_data" / "consult_eval_set.json"
)

SENSITIVE_PATTERNS = [
    re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"),
    re.compile(r"(?<!\d)\d{6}(?:18|19|20)\d{2}\d{7}[\dXx](?!\d)"),
    re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b"),
    re.compile(r"(?<!\d)20\d{10}(?!\d)"),
]


def _load_eval_set():
    return json.loads(EVAL_SET_PATH.read_text(encoding="utf-8"))


def _find_callable(module_name, *names):
    try:
        module = importlib.import_module(module_name)
    except ImportError:
        return None
    for name in names:
        target = getattr(module, name, None)
        if callable(target):
            return target
    return None


def test_consult_eval_set_uses_synthetic_questions_and_covers_required_categories():
    data = _load_eval_set()
    items = data["items"]
    categories = {item["category"] for item in items}

    assert categories >= {"网签", "三方", "档案", "解约", "盖章", "推荐表"}
    assert len(items) >= 12

    for item in items:
        assert item["id"].startswith("consult_")
        assert item["question"].strip()
        assert item["expected_keywords"]
        assert item["must_not_include"]
        text = json.dumps(item, ensure_ascii=False)
        assert not any(pattern.search(text) for pattern in SENSITIVE_PATTERNS)


def test_consult_response_exposes_citations_and_retrieval_status_contract(monkeypatch):
    monkeypatch.setattr(
        consult,
        "load_consult_knowledge",
        lambda: [
            {
                "source": "网签三方说明.md",
                "section": "网上签约后纸质三方",
                "content": "网签完成后，如学校或单位要求纸质三方，学生可在就业网下载协议并按学院、学校盖章流程办理。",
            }
        ],
    )
    client = TestClient(app)

    response = client.post("/consult/ask", json={"question": "网签后还需要纸质三方吗？"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "success"
    assert payload["retrieval_status"] in {"hit", "partial", "not_found"}
    assert payload.get("sources_detail") or payload.get("citations")

    citations = payload.get("sources_detail") or payload.get("citations")
    first = citations[0]
    assert first["source_file"]
    assert first.get("section_title") or first.get("chunk_title")
    assert first["snippet"]


def test_consult_not_found_routes_to_human_review_contract(monkeypatch):
    monkeypatch.setattr(
        consult,
        "load_consult_knowledge",
        lambda: [
            {
                "source": "就业手续.md",
                "section": "网签办理",
                "content": "网签完成后，学生应在就业网确认单位信息。",
            }
        ],
    )
    client = TestClient(app)

    response = client.post("/consult/ask", json={"question": "如何办理合成场景里的火星校区通行证？"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "not_found"
    assert payload["retrieval_status"] == "not_found"
    assert payload["sources"] == []
    assert payload.get("sources_detail", []) == []
    assert payload.get("handoff_required") is True
    assert "转人工" in payload["answer"] or "人工" in payload["answer"]


def test_llm_redaction_blocks_sensitive_consult_question_before_external_model():
    redact_or_block = _find_callable(
        "zhifutong.security",
        "redact_or_block_llm_text",
        "redact_or_block_llm_payload",
    )
    assert redact_or_block is not None

    result = redact_or_block(
        "学生张三，学号202612345678，手机号13800138000，想咨询三方协议。"
    )

    assert result["status"] in {"blocked", "redacted"}
    assert result["redaction"]["contains_sensitive_data"] is True
    assert "13800138000" not in result.get("text", "")
    assert "202612345678" not in result.get("text", "")


def test_consult_api_blocks_or_redacts_sensitive_input_contract(monkeypatch):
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

    response = client.post(
        "/consult/ask",
        json={"question": "我是测试学生，手机号13800138000，想问推荐表怎么补办。"},
    )

    assert response.status_code in {200, 400}
    payload = response.json()
    assert payload.get("redaction", {}).get("contains_sensitive_data") is True
    assert payload["status"] in {"blocked", "error", "success"}
    serialized = json.dumps(payload, ensure_ascii=False)
    assert "13800138000" not in serialized
