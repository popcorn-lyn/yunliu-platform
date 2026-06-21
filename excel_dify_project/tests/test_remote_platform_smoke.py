import importlib.util
import json
import sys
from pathlib import Path
from urllib.parse import urlparse


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "remote_platform_smoke.py"
SAMPLE_EXCEL = PROJECT_ROOT / "sample_data" / "employment_sample_anonymized.xlsx"
IDENTITY_SECRET = "signed-identity-secret-for-tests-123456"


class FakeHeaders(dict):
    def get(self, key, default=None):
        return super().get(key.lower(), default)


class FakeResponse:
    def __init__(self, payload=None, status=200, content_type="application/json", body=None):
        self.status = status
        self.headers = FakeHeaders({"content-type": content_type})
        if body is None:
            self._body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, bytes):
            self._body = body
        else:
            self._body = str(body).encode("utf-8")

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


def api_status_payload(**overrides):
    payload = {
        "status": "ok",
        "api_auth_enabled": True,
        "signed_identity_context_enabled": True,
        "historical_outputs_exposed": False,
        "output_ttl_hours": 24,
        "audit_retention_days": 30,
        "raw_detail_export_enabled": False,
    }
    payload.update(overrides)
    return payload


def fake_opener(request, timeout=20):
    path = urlparse(request.full_url).path
    protected_path = path in {
        "/excel/analyze",
        "/notice/generate",
        "/consult/ask",
        "/audit/events",
        "/audit/summary",
        "/files",
        "/docs",
        "/redoc",
        "/openapi.json",
    } or path.startswith("/download/")
    if request.headers.get("Authorization") != "Bearer expected-token":
        if protected_path:
            return FakeResponse({"detail": "Not authenticated"}, status=401)
        raise AssertionError(f"unexpected unauthenticated request to {path}")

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
    if path == "/app/":
        return FakeResponse(
            content_type="text/html; charset=utf-8",
            body="""<!doctype html>
<html>
  <head>
    <link rel="icon" href="/app/favicon.svg">
    <script type="module" src="/app/assets/index.js"></script>
    <link rel="stylesheet" href="/app/assets/index.css">
  </head>
  <body><div id="app"></div></body>
</html>
""",
        )
    if path == "/app/assets/index.js":
        return FakeResponse(content_type="application/javascript", body="console.log('ok')")
    if path == "/app/assets/index.css":
        return FakeResponse(content_type="text/css", body="body { color: #111; }")
    if path == "/app/favicon.svg":
        return FakeResponse(content_type="image/svg+xml", body="<svg></svg>")
    if path == "/api/status":
        return FakeResponse(api_status_payload())
    if path == "/demo/status":
        return FakeResponse({"status": "ready", "steps": [{"id": "analysis"}]})
    if path == "/audit/summary":
        if not (
            request.headers.get("X-zhifutong-identity")
            and request.headers.get("X-zhifutong-identity-signature")
        ):
            return FakeResponse({"detail": "Forbidden"}, status=403)
        return FakeResponse(
            {
                "status": "success",
                "window_days": 7,
                "total_events": 3,
                "earliest_timestamp": "2026-06-20T10:00:00",
                "latest_timestamp": "2026-06-20T12:00:00",
                "by_event": [{"key": "consult.ask", "count": 1}],
                "by_status_code": [{"key": "200", "count": 2}, {"key": "403", "count": 1}],
                "by_actor": [{"key": "authenticated", "count": 3}],
                "by_role": [{"key": "auditor", "count": 1}],
                "top_paths": [{"key": "/consult/ask", "count": 1}],
                "denied_events": [{"key": "rbac.denied", "count": 1}],
            }
        )
    if path == "/audit/events":
        if not (
            request.headers.get("X-zhifutong-identity")
            and request.headers.get("X-zhifutong-identity-signature")
        ):
            return FakeResponse({"detail": "Forbidden"}, status=403)
        return FakeResponse(
            {
                "status": "success",
                "count": 1,
                "event_filter": "",
                "limit": 1,
                "events": [
                    {
                        "timestamp": "2026-06-20T12:00:00",
                        "event": "consult.ask",
                        "request_id": "audit-query-001",
                        "status_code": 200,
                        "actor": "authenticated",
                        "role": "auditor",
                        "method": "POST",
                        "path": "/consult/ask",
                        "metadata": {"question": "[REDACTED]"},
                    }
                ],
            }
        )
    if path == "/excel/analyze":
        assert request.get_method() == "POST"
        content_type = request.headers.get("Content-type") or request.headers.get("Content-Type")
        assert "multipart/form-data" in content_type
        assert b"employment_sample_anonymized.xlsx" in request.data
        parsed_request = urlparse(request.full_url)
        return FakeResponse(
            {
                "status": "success",
                "total_count": 12,
                "data_quality_score": 96,
                "download_url": f"{parsed_request.scheme}://{parsed_request.netloc}/download/safe.xlsx",
                "output_filename": "safe.xlsx",
            }
        )
    if path == "/download/safe.xlsx":
        return FakeResponse(
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            body=b"PK\x03\x04xlsx",
        )
    if path == "/notice/generate":
        body_text = request.data.decode("utf-8") if isinstance(request.data, bytes) else ""
        if "13800138000" in body_text or "202612345678" in body_text:
            return FakeResponse(
                {
                    "status": "success",
                    "notice_type": "核查通知",
                    "notice_text": "请各学院核查手机号 138****8000、学号 2026********78 对应事项。",
                    "notice_redaction": {
                        "contains_sensitive_data": True,
                        "action": "redacted",
                        "redacted_fields": ["phone", "student_id"],
                    },
                    "llm_prompt": "手机号 138****8000，学号 2026********78",
                }
            )
        return FakeResponse({"status": "success", "notice_type": "核查通知", "notice_text": "请各学院核查。", "llm_prompt": "prompt"})
    if path == "/consult/ask":
        body_text = request.data.decode("utf-8") if isinstance(request.data, bytes) else ""
        if "13800138000" in body_text or "202612345678" in body_text:
            return FakeResponse(
                {
                    "status": "not_found",
                    "retrieval_status": "not_found",
                    "handoff_required": True,
                    "citations": [],
                    "redaction": {
                        "contains_sensitive_data": True,
                        "action": "redacted",
                        "redacted_fields": ["phone", "student_id"],
                    },
                    "llm_prompt": "手机号 138****8000，学号 2026********78",
                }
            )
        return FakeResponse({"status": "not_found", "retrieval_status": "not_found", "handoff_required": True, "citations": []})
    return FakeResponse({"status": "error"}, status=404)


def test_remote_platform_smoke_report_passes_without_leaking_token():
    smoke = load_smoke_module()

    report = smoke.run_remote_smoke(
        "https://zhifutong-demo.dlut.edu.cn",
        token="expected-token",
        identity_context_secret=IDENTITY_SECRET,
        sample_excel=SAMPLE_EXCEL,
        opener=fake_opener,
    )

    serialized = json.dumps(report, ensure_ascii=False)
    assert report["overall_status"] == "ready"
    assert {check["id"] for check in report["checks"]} >= {
        "healthz",
        "readyz",
        "frontend_app",
        "frontend_assets",
        "api_status",
        "demo_status",
        "audit_events_requires_auditor",
        "audit_summary_requires_auditor",
        "employment_analyze",
        "notice_generate",
        "notice_sensitive_redaction",
        "consult_ask",
        "consult_sensitive_redaction",
        "protected_endpoints_require_token",
        "operational_surfaces_require_token",
        "download_endpoint_requires_token",
        "download_endpoint_allows_token",
    }
    assert "expected-token" not in serialized

    protected = next(check for check in report["checks"] if check["id"] == "protected_endpoints_require_token")
    assert protected["status"] == "pass"
    assert protected["details"]["status_codes"] == {
        "employment_analyze": 401,
        "notice_generate": 401,
        "consult_ask": 401,
    }

    operational = next(check for check in report["checks"] if check["id"] == "operational_surfaces_require_token")
    assert operational["status"] == "pass"
    assert operational["details"]["status_codes"] == {
        "files": 401,
        "docs": 401,
        "redoc": 401,
        "openapi_json": 401,
    }

    download = next(check for check in report["checks"] if check["id"] == "download_endpoint_requires_token")
    assert download["status"] == "pass"
    assert download["details"] == {
        "download_path": "/download/safe.xlsx",
        "status_code": 401,
    }

    download_allowed = next(check for check in report["checks"] if check["id"] == "download_endpoint_allows_token")
    assert download_allowed["status"] == "pass"
    assert download_allowed["details"] == {
        "download_path": "/download/safe.xlsx",
        "status_code": 200,
        "content_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "byte_count": 8,
        "xlsx_zip_header": True,
    }

    audit_events = next(check for check in report["checks"] if check["id"] == "audit_events_requires_auditor")
    assert audit_events["status"] == "pass"
    assert audit_events["details"] == {
        "identity_secret_configured": True,
        "non_auditor_status_code": 403,
        "auditor_status_code": 200,
        "limit": 1,
        "returned_count": 1,
        "has_events_array": True,
        "sensitive_finding_count": 0,
        "sensitive_finding_types": [],
    }
    assert "events" not in audit_events["details"]

    audit = next(check for check in report["checks"] if check["id"] == "audit_summary_requires_auditor")
    assert audit["status"] == "pass"
    assert audit["details"]["identity_secret_configured"] is True
    assert audit["details"]["non_auditor_status_code"] == 403
    assert audit["details"]["auditor_status_code"] == 200

    notice_sensitive = next(check for check in report["checks"] if check["id"] == "notice_sensitive_redaction")
    assert notice_sensitive["status"] == "pass"
    assert notice_sensitive["details"]["contains_sensitive_data"] is True
    assert {"phone", "student_id"} <= set(notice_sensitive["details"]["redacted_fields"])
    assert notice_sensitive["details"]["sensitive_finding_count"] == 0

    consult_sensitive = next(check for check in report["checks"] if check["id"] == "consult_sensitive_redaction")
    assert consult_sensitive["status"] == "pass"
    assert consult_sensitive["details"]["contains_sensitive_data"] is True
    assert {"phone", "student_id"} <= set(consult_sensitive["details"]["redacted_fields"])
    assert consult_sensitive["details"]["sensitive_finding_count"] == 0


def test_remote_platform_smoke_redacts_sensitive_transport_errors():
    smoke = load_smoke_module()
    signature = "sha256=" + "a" * 64

    def leaking_transport_opener(request, timeout=20):
        if urlparse(request.full_url).path == "/healthz":
            raise OSError(
                "proxy echoed Authorization: Bearer expected-token, "
                "api_token=expected-token, "
                "X-API-Token: expected-token, "
                f"X-Zhifutong-Identity-Signature: {signature}, "
                "student phone 13800138000"
            )
        return fake_opener(request, timeout)

    report = smoke.run_remote_smoke(
        "https://zhifutong-demo.dlut.edu.cn",
        token="expected-token",
        identity_context_secret=IDENTITY_SECRET,
        sample_excel=SAMPLE_EXCEL,
        opener=leaking_transport_opener,
    )

    serialized = json.dumps(report, ensure_ascii=False)
    healthz = next(check for check in report["checks"] if check["id"] == "healthz")
    assert report["overall_status"] == "failed"
    assert healthz["status"] == "fail"
    assert "transport_error" in healthz["details"]
    assert "expected-token" not in serialized
    assert signature not in serialized
    assert "13800138000" not in serialized
    assert "Bearer <token>" in serialized
    assert "api_token=<token>" in serialized
    assert "X-API-Token: <token>" in serialized
    assert "X-Zhifutong-Identity-Signature: <signature>" in serialized
    assert "138****8000" in serialized


def test_remote_platform_smoke_uses_token_from_environment(monkeypatch):
    smoke = load_smoke_module()
    monkeypatch.setenv("ZHIFUTONG_API_TOKEN", "expected-token")
    monkeypatch.setenv("ZHIFUTONG_IDENTITY_CONTEXT_SECRET", IDENTITY_SECRET)

    report = smoke.run_remote_smoke(
        "https://zhifutong-demo.dlut.edu.cn",
        token=smoke.resolve_cli_token("", "ZHIFUTONG_API_TOKEN"),
        identity_context_secret=smoke.resolve_identity_context_secret("ZHIFUTONG_IDENTITY_CONTEXT_SECRET"),
        sample_excel=SAMPLE_EXCEL,
        opener=fake_opener,
    )

    assert report["overall_status"] == "ready"


def test_remote_platform_smoke_prefers_explicit_token(monkeypatch):
    smoke = load_smoke_module()
    monkeypatch.setenv("ZHIFUTONG_API_TOKEN", "wrong-token")

    assert smoke.resolve_cli_token(" expected-token ", "ZHIFUTONG_API_TOKEN") == "expected-token"


def test_remote_platform_smoke_fails_without_identity_secret():
    smoke = load_smoke_module()

    report = smoke.run_remote_smoke(
        "https://zhifutong-demo.dlut.edu.cn",
        token="expected-token",
        identity_context_secret="",
        sample_excel=SAMPLE_EXCEL,
        opener=fake_opener,
    )

    audit = next(check for check in report["checks"] if check["id"] == "audit_summary_requires_auditor")
    audit_events = next(check for check in report["checks"] if check["id"] == "audit_events_requires_auditor")
    assert report["overall_status"] == "failed"
    assert audit["status"] == "fail"
    assert audit_events["status"] == "fail"
    assert audit["details"]["identity_secret_configured"] is False
    assert audit_events["details"]["identity_secret_configured"] is False


def test_remote_platform_smoke_fails_when_audit_summary_allows_business_role():
    smoke = load_smoke_module()

    def unprotected_audit_opener(request, timeout=20):
        if urlparse(request.full_url).path == "/audit/summary":
            return FakeResponse(
                {
                    "status": "success",
                    "window_days": 7,
                    "total_events": 1,
                    "by_event": [],
                    "by_status_code": [],
                    "by_actor": [],
                    "by_role": [],
                    "top_paths": [],
                    "denied_events": [],
                }
            )
        return fake_opener(request, timeout)

    report = smoke.run_remote_smoke(
        "https://zhifutong-demo.dlut.edu.cn",
        token="expected-token",
        identity_context_secret=IDENTITY_SECRET,
        sample_excel=SAMPLE_EXCEL,
        opener=unprotected_audit_opener,
    )

    audit = next(check for check in report["checks"] if check["id"] == "audit_summary_requires_auditor")
    assert report["overall_status"] == "failed"
    assert audit["status"] == "fail"
    assert audit["details"]["non_auditor_status_code"] == 200


def test_remote_platform_smoke_fails_when_audit_events_allow_business_role():
    smoke = load_smoke_module()

    def unprotected_audit_events_opener(request, timeout=20):
        if urlparse(request.full_url).path == "/audit/events":
            return FakeResponse(
                {
                    "status": "success",
                    "count": 0,
                    "event_filter": "",
                    "limit": 1,
                    "events": [],
                }
            )
        return fake_opener(request, timeout)

    report = smoke.run_remote_smoke(
        "https://zhifutong-demo.dlut.edu.cn",
        token="expected-token",
        identity_context_secret=IDENTITY_SECRET,
        sample_excel=SAMPLE_EXCEL,
        opener=unprotected_audit_events_opener,
    )

    audit_events = next(check for check in report["checks"] if check["id"] == "audit_events_requires_auditor")
    assert report["overall_status"] == "failed"
    assert audit_events["status"] == "fail"
    assert audit_events["details"]["non_auditor_status_code"] == 200


def test_remote_platform_smoke_fails_when_audit_events_count_exceeds_limit():
    smoke = load_smoke_module()

    def unbounded_audit_events_opener(request, timeout=20):
        if (
            urlparse(request.full_url).path == "/audit/events"
            and request.headers.get("X-zhifutong-identity")
            and request.headers.get("X-zhifutong-identity-signature")
        ):
            return FakeResponse(
                {
                    "status": "success",
                    "count": 2,
                    "event_filter": "",
                    "limit": 1,
                    "events": [
                        {
                            "timestamp": "2026-06-20T12:00:00",
                            "event": "consult.ask",
                            "request_id": "audit-query-001",
                            "status_code": 200,
                            "actor": "authenticated",
                            "role": "auditor",
                            "method": "POST",
                            "path": "/consult/ask",
                            "metadata": {},
                        }
                    ],
                }
            )
        return fake_opener(request, timeout)

    report = smoke.run_remote_smoke(
        "https://zhifutong-demo.dlut.edu.cn",
        token="expected-token",
        identity_context_secret=IDENTITY_SECRET,
        sample_excel=SAMPLE_EXCEL,
        opener=unbounded_audit_events_opener,
    )

    audit_events = next(check for check in report["checks"] if check["id"] == "audit_events_requires_auditor")
    assert report["overall_status"] == "failed"
    assert audit_events["status"] == "fail"
    assert audit_events["details"]["limit"] == 1
    assert audit_events["details"]["returned_count"] == 2


def test_remote_platform_smoke_fails_when_audit_events_include_sensitive_values():
    smoke = load_smoke_module()

    def sensitive_audit_events_opener(request, timeout=20):
        if (
            urlparse(request.full_url).path == "/audit/events"
            and request.headers.get("X-zhifutong-identity")
            and request.headers.get("X-zhifutong-identity-signature")
        ):
            return FakeResponse(
                {
                    "status": "success",
                    "count": 1,
                    "event_filter": "",
                    "limit": 1,
                    "events": [
                        {
                            "timestamp": "2026-06-20T12:00:00",
                            "event": "consult.ask",
                            "request_id": "audit-query-001",
                            "status_code": 200,
                            "actor": "authenticated",
                            "role": "auditor",
                            "method": "POST",
                            "path": "/consult/ask",
                            "metadata": {"question": "手机号 13800138000"},
                        }
                    ],
                }
            )
        return fake_opener(request, timeout)

    report = smoke.run_remote_smoke(
        "https://zhifutong-demo.dlut.edu.cn",
        token="expected-token",
        identity_context_secret=IDENTITY_SECRET,
        sample_excel=SAMPLE_EXCEL,
        opener=sensitive_audit_events_opener,
    )

    serialized = json.dumps(report, ensure_ascii=False)
    audit_events = next(check for check in report["checks"] if check["id"] == "audit_events_requires_auditor")
    assert report["overall_status"] == "failed"
    assert audit_events["status"] == "fail"
    assert audit_events["details"]["sensitive_finding_count"] == 1
    assert audit_events["details"]["sensitive_finding_types"] == ["phone"]
    assert "13800138000" not in serialized


def test_remote_platform_smoke_fails_when_sensitive_consult_response_leaks_value():
    smoke = load_smoke_module()

    def leaking_consult_opener(request, timeout=20):
        if (
            urlparse(request.full_url).path == "/consult/ask"
            and request.headers.get("Authorization") == "Bearer expected-token"
            and isinstance(request.data, bytes)
            and b"13800138000" in request.data
        ):
            return FakeResponse(
                {
                    "status": "not_found",
                    "retrieval_status": "not_found",
                    "handoff_required": True,
                    "citations": [],
                    "answer": "请联系手机号 13800138000",
                    "redaction": {
                        "contains_sensitive_data": True,
                        "redacted_fields": ["phone", "student_id"],
                    },
                }
            )
        return fake_opener(request, timeout)

    report = smoke.run_remote_smoke(
        "https://zhifutong-demo.dlut.edu.cn",
        token="expected-token",
        identity_context_secret=IDENTITY_SECRET,
        sample_excel=SAMPLE_EXCEL,
        opener=leaking_consult_opener,
    )

    serialized = json.dumps(report, ensure_ascii=False)
    consult_sensitive = next(check for check in report["checks"] if check["id"] == "consult_sensitive_redaction")
    assert report["overall_status"] == "failed"
    assert consult_sensitive["status"] == "fail"
    assert consult_sensitive["details"]["sensitive_finding_count"] == 1
    assert consult_sensitive["details"]["sensitive_finding_types"] == ["phone"]
    assert "13800138000" not in serialized


def test_remote_platform_smoke_fails_when_sensitive_notice_response_leaks_value():
    smoke = load_smoke_module()

    def leaking_notice_opener(request, timeout=20):
        if (
            urlparse(request.full_url).path == "/notice/generate"
            and request.headers.get("Authorization") == "Bearer expected-token"
            and isinstance(request.data, bytes)
            and b"13800138000" in request.data
        ):
            return FakeResponse(
                {
                    "status": "success",
                    "notice_type": "核查通知",
                    "notice_text": "请核查手机号 13800138000",
                    "notice_redaction": {
                        "contains_sensitive_data": True,
                        "redacted_fields": ["phone", "student_id"],
                    },
                }
            )
        return fake_opener(request, timeout)

    report = smoke.run_remote_smoke(
        "https://zhifutong-demo.dlut.edu.cn",
        token="expected-token",
        identity_context_secret=IDENTITY_SECRET,
        sample_excel=SAMPLE_EXCEL,
        opener=leaking_notice_opener,
    )

    serialized = json.dumps(report, ensure_ascii=False)
    notice_sensitive = next(check for check in report["checks"] if check["id"] == "notice_sensitive_redaction")
    assert report["overall_status"] == "failed"
    assert notice_sensitive["status"] == "fail"
    assert notice_sensitive["details"]["sensitive_finding_count"] == 1
    assert notice_sensitive["details"]["sensitive_finding_types"] == ["phone"]
    assert "13800138000" not in serialized


def test_remote_platform_smoke_warns_for_public_http():
    smoke = load_smoke_module()

    report = smoke.run_remote_smoke(
        "http://zhifutong-demo.dlut.edu.cn",
        token="expected-token",
        identity_context_secret=IDENTITY_SECRET,
        sample_excel=SAMPLE_EXCEL,
        opener=fake_opener,
    )

    assert report["overall_status"] == "ready_with_warnings"
    assert report["checks"][0]["id"] == "public_https"
    assert report["checks"][0]["status"] == "warn"


def test_remote_platform_smoke_fails_when_remote_auth_is_disabled():
    smoke = load_smoke_module()

    def auth_disabled_opener(request, timeout=20):
        if urlparse(request.full_url).path == "/api/status":
            return FakeResponse(api_status_payload(api_auth_enabled=False))
        return fake_opener(request, timeout)

    report = smoke.run_remote_smoke(
        "https://zhifutong-demo.dlut.edu.cn",
        token="expected-token",
        identity_context_secret=IDENTITY_SECRET,
        sample_excel=SAMPLE_EXCEL,
        opener=auth_disabled_opener,
    )

    api_status = next(check for check in report["checks"] if check["id"] == "api_status")
    assert report["overall_status"] == "failed"
    assert api_status["status"] == "fail"
    assert api_status["details"]["api_auth_enabled"] is False


def test_remote_platform_smoke_fails_when_historical_outputs_are_exposed():
    smoke = load_smoke_module()

    def historical_outputs_opener(request, timeout=20):
        if urlparse(request.full_url).path == "/api/status":
            return FakeResponse(api_status_payload(historical_outputs_exposed=True))
        return fake_opener(request, timeout)

    report = smoke.run_remote_smoke(
        "https://zhifutong-demo.dlut.edu.cn",
        token="expected-token",
        identity_context_secret=IDENTITY_SECRET,
        sample_excel=SAMPLE_EXCEL,
        opener=historical_outputs_opener,
    )

    api_status = next(check for check in report["checks"] if check["id"] == "api_status")
    assert report["overall_status"] == "failed"
    assert api_status["status"] == "fail"
    assert api_status["details"]["historical_outputs_exposed"] is True


def test_remote_platform_smoke_fails_when_output_ttl_is_too_long():
    smoke = load_smoke_module()

    def ttl_opener(request, timeout=20):
        if urlparse(request.full_url).path == "/api/status":
            return FakeResponse(api_status_payload(output_ttl_hours=999))
        return fake_opener(request, timeout)

    report = smoke.run_remote_smoke(
        "https://zhifutong-demo.dlut.edu.cn",
        token="expected-token",
        identity_context_secret=IDENTITY_SECRET,
        sample_excel=SAMPLE_EXCEL,
        opener=ttl_opener,
    )

    api_status = next(check for check in report["checks"] if check["id"] == "api_status")
    assert report["overall_status"] == "failed"
    assert api_status["status"] == "fail"
    assert api_status["details"]["output_ttl_hours"] == 999


def test_remote_platform_smoke_fails_when_audit_retention_is_invalid():
    smoke = load_smoke_module()

    def retention_opener(request, timeout=20):
        if urlparse(request.full_url).path == "/api/status":
            return FakeResponse(api_status_payload(audit_retention_days=0))
        return fake_opener(request, timeout)

    report = smoke.run_remote_smoke(
        "https://zhifutong-demo.dlut.edu.cn",
        token="expected-token",
        identity_context_secret=IDENTITY_SECRET,
        sample_excel=SAMPLE_EXCEL,
        opener=retention_opener,
    )

    api_status = next(check for check in report["checks"] if check["id"] == "api_status")
    assert report["overall_status"] == "failed"
    assert api_status["status"] == "fail"
    assert api_status["details"]["audit_retention_days"] == 0


def test_remote_platform_smoke_fails_when_raw_detail_export_is_enabled():
    smoke = load_smoke_module()

    def raw_export_opener(request, timeout=20):
        if urlparse(request.full_url).path == "/api/status":
            return FakeResponse(api_status_payload(raw_detail_export_enabled=True))
        return fake_opener(request, timeout)

    report = smoke.run_remote_smoke(
        "https://zhifutong-demo.dlut.edu.cn",
        token="expected-token",
        identity_context_secret=IDENTITY_SECRET,
        sample_excel=SAMPLE_EXCEL,
        opener=raw_export_opener,
    )

    api_status = next(check for check in report["checks"] if check["id"] == "api_status")
    assert report["overall_status"] == "failed"
    assert api_status["status"] == "fail"
    assert api_status["details"]["raw_detail_export_enabled"] is True


def test_remote_platform_smoke_fails_when_plugin_allows_missing_token():
    smoke = load_smoke_module()

    def unprotected_notice_opener(request, timeout=20):
        if (
            urlparse(request.full_url).path == "/notice/generate"
            and request.headers.get("Authorization") != "Bearer expected-token"
        ):
            return FakeResponse({"status": "success", "notice_text": "unprotected"})
        return fake_opener(request, timeout)

    report = smoke.run_remote_smoke(
        "https://zhifutong-demo.dlut.edu.cn",
        token="expected-token",
        identity_context_secret=IDENTITY_SECRET,
        sample_excel=SAMPLE_EXCEL,
        opener=unprotected_notice_opener,
    )

    protected = next(check for check in report["checks"] if check["id"] == "protected_endpoints_require_token")
    assert report["overall_status"] == "failed"
    assert protected["status"] == "fail"
    assert protected["details"]["status_codes"]["notice_generate"] == 200


def test_remote_platform_smoke_fails_when_operational_surface_allows_missing_token():
    smoke = load_smoke_module()

    def unprotected_docs_opener(request, timeout=20):
        if (
            urlparse(request.full_url).path == "/docs"
            and request.headers.get("Authorization") != "Bearer expected-token"
        ):
            return FakeResponse(content_type="text/html; charset=utf-8", body="<html>docs</html>")
        return fake_opener(request, timeout)

    report = smoke.run_remote_smoke(
        "https://zhifutong-demo.dlut.edu.cn",
        token="expected-token",
        identity_context_secret=IDENTITY_SECRET,
        sample_excel=SAMPLE_EXCEL,
        opener=unprotected_docs_opener,
    )

    operational = next(check for check in report["checks"] if check["id"] == "operational_surfaces_require_token")
    assert report["overall_status"] == "failed"
    assert operational["status"] == "fail"
    assert operational["details"]["status_codes"]["docs"] == 200


def test_remote_platform_smoke_fails_when_download_allows_missing_token():
    smoke = load_smoke_module()

    def unprotected_download_opener(request, timeout=20):
        if (
            urlparse(request.full_url).path == "/download/safe.xlsx"
            and request.headers.get("Authorization") != "Bearer expected-token"
        ):
            return FakeResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", body=b"xlsx")
        return fake_opener(request, timeout)

    report = smoke.run_remote_smoke(
        "https://zhifutong-demo.dlut.edu.cn",
        token="expected-token",
        identity_context_secret=IDENTITY_SECRET,
        sample_excel=SAMPLE_EXCEL,
        opener=unprotected_download_opener,
    )

    download = next(check for check in report["checks"] if check["id"] == "download_endpoint_requires_token")
    assert report["overall_status"] == "failed"
    assert download["status"] == "fail"
    assert download["details"]["download_path"] == "/download/safe.xlsx"
    assert download["details"]["status_code"] == 200


def test_remote_platform_smoke_rejects_download_url_with_query_token_without_leaking_it():
    smoke = load_smoke_module()

    def query_token_download_opener(request, timeout=20):
        if urlparse(request.full_url).path == "/excel/analyze":
            parsed_request = urlparse(request.full_url)
            return FakeResponse(
                {
                    "status": "success",
                    "total_count": 12,
                    "data_quality_score": 96,
                    "download_url": (
                        f"{parsed_request.scheme}://{parsed_request.netloc}"
                        "/download/safe.xlsx?api_token=expected-token"
                    ),
                    "output_filename": "safe.xlsx",
                }
            )
        return fake_opener(request, timeout)

    report = smoke.run_remote_smoke(
        "https://zhifutong-demo.dlut.edu.cn",
        token="expected-token",
        identity_context_secret=IDENTITY_SECRET,
        sample_excel=SAMPLE_EXCEL,
        opener=query_token_download_opener,
    )

    serialized = json.dumps(report, ensure_ascii=False)
    employment = next(check for check in report["checks"] if check["id"] == "employment_analyze")
    download = next(check for check in report["checks"] if check["id"] == "download_endpoint_requires_token")
    download_allowed = next(check for check in report["checks"] if check["id"] == "download_endpoint_allows_token")
    assert report["overall_status"] == "failed"
    assert "expected-token" not in serialized
    assert employment["details"]["has_download_url"] is True
    assert employment["details"]["has_safe_download_path"] is False
    assert download["status"] == "fail"
    assert download["details"]["download_path"] == ""
    assert download_allowed["status"] == "fail"
    assert download_allowed["details"]["download_path"] == ""


def test_remote_platform_smoke_fails_when_token_download_is_not_xlsx():
    smoke = load_smoke_module()

    def invalid_download_opener(request, timeout=20):
        if (
            urlparse(request.full_url).path == "/download/safe.xlsx"
            and request.headers.get("Authorization") == "Bearer expected-token"
        ):
            return FakeResponse(content_type="application/octet-stream", body=b"not-an-xlsx")
        return fake_opener(request, timeout)

    report = smoke.run_remote_smoke(
        "https://zhifutong-demo.dlut.edu.cn",
        token="expected-token",
        identity_context_secret=IDENTITY_SECRET,
        sample_excel=SAMPLE_EXCEL,
        opener=invalid_download_opener,
    )

    download = next(check for check in report["checks"] if check["id"] == "download_endpoint_allows_token")
    assert report["overall_status"] == "failed"
    assert download["status"] == "fail"
    assert download["details"]["download_path"] == "/download/safe.xlsx"
    assert download["details"]["status_code"] == 200
    assert download["details"]["byte_count"] == 11
    assert download["details"]["xlsx_zip_header"] is False


def test_remote_platform_smoke_fails_on_plugin_error():
    smoke = load_smoke_module()

    def failing_opener(request, timeout=20):
        if request.full_url.endswith("/notice/generate"):
            return FakeResponse({"status": "error"}, status=500)
        return fake_opener(request, timeout)

    report = smoke.run_remote_smoke(
        "https://zhifutong-demo.dlut.edu.cn",
        token="expected-token",
        identity_context_secret=IDENTITY_SECRET,
        sample_excel=SAMPLE_EXCEL,
        opener=failing_opener,
    )

    notice = next(check for check in report["checks"] if check["id"] == "notice_generate")
    assert report["overall_status"] == "failed"
    assert notice["status"] == "fail"


def test_remote_platform_smoke_fails_when_frontend_asset_is_missing():
    smoke = load_smoke_module()

    def missing_asset_opener(request, timeout=20):
        if urlparse(request.full_url).path == "/app/assets/index.css":
            return FakeResponse({"status": "not_found"}, status=404)
        return fake_opener(request, timeout)

    report = smoke.run_remote_smoke(
        "https://zhifutong-demo.dlut.edu.cn",
        token="expected-token",
        identity_context_secret=IDENTITY_SECRET,
        sample_excel=SAMPLE_EXCEL,
        opener=missing_asset_opener,
    )

    frontend_assets = next(check for check in report["checks"] if check["id"] == "frontend_assets")
    assert report["overall_status"] == "failed"
    assert frontend_assets["status"] == "fail"
    assert "/app/assets/index.css" in frontend_assets["details"]["failed_paths"]


def test_remote_platform_smoke_fails_when_frontend_html_exposes_token_marker():
    smoke = load_smoke_module()

    def leaking_frontend_opener(request, timeout=20):
        if urlparse(request.full_url).path == "/app/":
            return FakeResponse(
                content_type="text/html; charset=utf-8",
                body="""<!doctype html>
<html>
  <head><script type="module" src="/app/assets/index.js"></script></head>
  <body><div id="app" data-href="/app/?api_token=expected-token"></div></body>
</html>
""",
            )
        return fake_opener(request, timeout)

    report = smoke.run_remote_smoke(
        "https://zhifutong-demo.dlut.edu.cn",
        token="expected-token",
        identity_context_secret=IDENTITY_SECRET,
        sample_excel=SAMPLE_EXCEL,
        opener=leaking_frontend_opener,
    )

    frontend_app = next(check for check in report["checks"] if check["id"] == "frontend_app")
    assert report["overall_status"] == "failed"
    assert frontend_app["status"] == "fail"


def test_remote_platform_smoke_rejects_base_url_with_query_token():
    smoke = load_smoke_module()

    try:
        smoke.normalize_base_url("https://zhifutong-demo.dlut.edu.cn?api_token=<token>")
    except ValueError as exc:
        assert "must not contain credentials" in str(exc)
    else:
        raise AssertionError("query tokens must be rejected")


def test_remote_platform_smoke_rejects_base_url_credentials():
    smoke = load_smoke_module()

    try:
        smoke.normalize_base_url("https://user:secret@zhifutong-demo.dlut.edu.cn")
    except ValueError as exc:
        assert "must not contain credentials" in str(exc)
    else:
        raise AssertionError("URL credentials must be rejected")


def test_remote_platform_smoke_rejects_placeholder_base_url():
    smoke = load_smoke_module()

    try:
        smoke.normalize_base_url("https://your-demo-domain.example")
    except ValueError as exc:
        assert "real deployed backend URL" in str(exc)
    else:
        raise AssertionError("placeholder base URLs must be rejected")


def test_remote_platform_smoke_rejects_non_ascii_placeholder_base_url():
    smoke = load_smoke_module()

    try:
        smoke.normalize_base_url("https://\u771f\u5b9e\u540e\u7aef\u57df\u540d")
    except ValueError as exc:
        assert "real deployed backend URL" in str(exc)
    else:
        raise AssertionError("non-ASCII template base URLs must be rejected")


def test_remote_platform_smoke_normalizes_whitespace_and_trailing_slash():
    smoke = load_smoke_module()

    assert (
        smoke.normalize_base_url("  https://zhifutong-demo.dlut.edu.cn/api/  ")
        == "https://zhifutong-demo.dlut.edu.cn/api"
    )


def test_remote_platform_smoke_rejects_unsafe_download_url_parts():
    smoke = load_smoke_module()

    assert (
        smoke.safe_same_origin_download_path("/download/safe.xlsx", "https://zhifutong-demo.dlut.edu.cn")
        == "/download/safe.xlsx"
    )
    assert smoke.safe_same_origin_download_path("/download/safe.xlsx?api_token=secret", "https://zhifutong-demo.dlut.edu.cn") == ""
    assert smoke.safe_same_origin_download_path("/download/safe.xlsx#token", "https://zhifutong-demo.dlut.edu.cn") == ""
    assert smoke.safe_same_origin_download_path("https://user:secret@zhifutong-demo.dlut.edu.cn/download/safe.xlsx", "https://zhifutong-demo.dlut.edu.cn") == ""
    assert smoke.safe_same_origin_download_path("https://other-demo.dlut.edu.cn/download/safe.xlsx", "https://zhifutong-demo.dlut.edu.cn") == ""
