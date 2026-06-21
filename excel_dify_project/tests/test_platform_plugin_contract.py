import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from zhifutong import consult
from zhifutong.app import app


REPO_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = REPO_ROOT / "docs" / "platform" / "plugin_manifest.json"
SAMPLE_EXCEL = PROJECT_ROOT / "sample_data" / "employment_sample_anonymized.xlsx"


TYPE_CHECKS = {
    "array": list,
    "boolean": bool,
    "number": (int, float),
    "object": dict,
    "string": str,
}


def load_plugins() -> dict[str, dict[str, Any]]:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    return {plugin["id"]: plugin for plugin in manifest["plugins"]}


def assert_manifest_outputs_match_payload(plugin: dict[str, Any], payload: dict[str, Any]):
    for output in plugin["outputs"]:
        field = output["field"]
        assert field in payload, f"{plugin['id']} missing manifest output field: {field}"

        if not output["required"]:
            continue

        expected_type = output["type"]
        assert isinstance(payload[field], TYPE_CHECKS[expected_type])
        if expected_type == "number":
            assert not isinstance(payload[field], bool)
        if expected_type == "string":
            assert payload[field].strip()


def test_employment_analyze_platform_manifest_outputs_match_api():
    client = TestClient(app)
    plugin = load_plugins()["employment_analyze"]

    with SAMPLE_EXCEL.open("rb") as file_obj:
        response = client.post(
            plugin["path"],
            files={
                "excel_file": (
                    SAMPLE_EXCEL.name,
                    file_obj,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "success"
    assert payload["received_field"] == "excel_file"
    assert_manifest_outputs_match_payload(plugin, payload)


def test_notice_generate_platform_manifest_outputs_match_api():
    client = TestClient(app)
    plugin = load_plugins()["notice_generate"]

    response = client.post(
        plugin["path"],
        json={
            "topic": "就业数据核查",
            "audience": "各学部、学院",
            "deadline": "2026年6月20日17:00前",
            "notice_type": "核查通知",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "success"
    assert_manifest_outputs_match_payload(plugin, payload)


def test_consult_ask_platform_manifest_outputs_match_api(monkeypatch):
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
    plugin = load_plugins()["consult_ask"]

    response = client.post(plugin["path"], json={"question": "网签后还需要纸质三方吗？"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "success"
    assert payload["retrieval_status"] == "hit"
    assert_manifest_outputs_match_payload(plugin, payload)


def test_platform_plugin_invalid_request_uses_public_error_shape():
    client = TestClient(app)

    response = client.post("/consult/ask", json={"question": "   "})

    assert response.status_code == 400
    assert response.json() == {
        "status": "error",
        "error_code": "CONSULT_EMPTY_QUESTION",
        "message": "请先输入学生问题。",
    }
