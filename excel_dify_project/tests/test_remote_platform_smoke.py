import importlib.util
import json
import sys
from pathlib import Path
from urllib.parse import urlparse


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "remote_platform_smoke.py"
SAMPLE_EXCEL = PROJECT_ROOT / "sample_data" / "employment_sample_anonymized.xlsx"


class FakeHeaders(dict):
    def get(self, key, default=None):
        return super().get(key.lower(), default)


class FakeResponse:
    def __init__(self, payload, status=200, content_type="application/json"):
        self.status = status
        self.headers = FakeHeaders({"content-type": content_type})
        self._body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def load_smoke_module():
    spec = importlib.util.spec_from_file_location("remote_platform_smoke", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def fake_opener(request, timeout=20):
    assert request.headers.get("Authorization") == "Bearer expected-token"
    path = urlparse(request.full_url).path

    if path == "/healthz":
        return FakeResponse({"status": "ok", "version": "3.1.0"})
    if path == "/readyz":
        return FakeResponse(
            {
                "status": "ready",
                "checks": [
                    {"id": "sample_data", "status": "pass"},
                    {"id": "frontend_build", "status": "pass"},
                ],
            }
        )
    if path == "/api/status":
        return FakeResponse({"status": "ok", "api_auth_enabled": True, "raw_detail_export_enabled": False})
    if path == "/demo/status":
        return FakeResponse({"status": "ready", "steps": [{"id": "analysis"}]})
    if path == "/excel/analyze":
        assert request.get_method() == "POST"
        content_type = request.headers.get("Content-type") or request.headers.get("Content-Type")
        assert "multipart/form-data" in content_type
        assert b"employment_sample_anonymized.xlsx" in request.data
        return FakeResponse(
            {
                "status": "success",
                "total_count": 12,
                "data_quality_score": 96,
                "download_url": "https://example.edu/download/safe.xlsx",
            }
        )
    if path == "/notice/generate":
        return FakeResponse({"status": "success", "notice_type": "核查通知", "notice_text": "请各学院核查。", "llm_prompt": "prompt"})
    if path == "/consult/ask":
        return FakeResponse({"status": "not_found", "retrieval_status": "not_found", "handoff_required": True, "citations": []})
    return FakeResponse({"status": "error"}, status=404)


def test_remote_platform_smoke_report_passes_without_leaking_token():
    smoke = load_smoke_module()

    report = smoke.run_remote_smoke(
        "https://example.edu",
        token="expected-token",
        sample_excel=SAMPLE_EXCEL,
        opener=fake_opener,
    )

    serialized = json.dumps(report, ensure_ascii=False)
    assert report["overall_status"] == "ready"
    assert {check["id"] for check in report["checks"]} >= {
        "healthz",
        "readyz",
        "api_status",
        "demo_status",
        "employment_analyze",
        "notice_generate",
        "consult_ask",
    }
    assert "expected-token" not in serialized


def test_remote_platform_smoke_warns_for_public_http():
    smoke = load_smoke_module()

    report = smoke.run_remote_smoke(
        "http://example.edu",
        token="expected-token",
        sample_excel=SAMPLE_EXCEL,
        opener=fake_opener,
    )

    assert report["overall_status"] == "ready_with_warnings"
    assert report["checks"][0]["id"] == "public_https"
    assert report["checks"][0]["status"] == "warn"


def test_remote_platform_smoke_fails_on_plugin_error():
    smoke = load_smoke_module()

    def failing_opener(request, timeout=20):
        if request.full_url.endswith("/notice/generate"):
            return FakeResponse({"status": "error"}, status=500)
        return fake_opener(request, timeout)

    report = smoke.run_remote_smoke(
        "https://example.edu",
        token="expected-token",
        sample_excel=SAMPLE_EXCEL,
        opener=failing_opener,
    )

    notice = next(check for check in report["checks"] if check["id"] == "notice_generate")
    assert report["overall_status"] == "failed"
    assert notice["status"] == "fail"


def test_remote_platform_smoke_rejects_base_url_with_query_token():
    smoke = load_smoke_module()

    try:
        smoke.normalize_base_url("https://example.edu?api_token=<token>")
    except ValueError as exc:
        assert "must not contain query" in str(exc)
    else:
        raise AssertionError("query tokens must be rejected")


def test_remote_platform_smoke_normalizes_whitespace_and_trailing_slash():
    smoke = load_smoke_module()

    assert smoke.normalize_base_url("  https://example.edu/api/  ") == "https://example.edu/api"
