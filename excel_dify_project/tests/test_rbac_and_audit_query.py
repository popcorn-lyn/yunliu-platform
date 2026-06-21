import json
import os
import subprocess
import sys
from io import BytesIO
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

import zhifutong.app as app_module
from zhifutong import security
from zhifutong.app import app
from zhifutong.resource_registry import load_generated_file_registry, save_generated_file_registry
from zhifutong.security import cleanup_expired_audit_events


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class RbacSettings:
    def __init__(self, root: Path):
        self.output_dir = root / "outputs"
        self.output_dir.mkdir()
        self.audit_log_enabled = True
        self.audit_log_file = root / "logs" / "audit.log"
        self.audit_retention_days = 30
        self.allow_historical_outputs = False
        self.api_token = "expected-token"
        self.default_role = "employment_admin"
        self.trust_proxy_headers = False
        self.identity_context_secret = ""
        self.export_raw_detail = False
        self.max_upload_size_mb = 20
        self.debug_errors = False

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


def write_event(path: Path, event: str, timestamp: datetime, http_status: int = 200, **metadata):
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "timestamp": timestamp.isoformat(timespec="seconds"),
        "event": event,
        "request_id": f"seed-{event}",
        "status_code": http_status,
        "actor": "system",
        "role": "system",
        "method": "SYSTEM",
        "path": "/seed",
        "metadata": metadata,
    }
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def test_audit_events_still_requires_token(tmp_path, monkeypatch):
    settings = RbacSettings(tmp_path)
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)

    client = TestClient(app)
    response = client.get("/audit/events")

    assert response.status_code == 401
    records = read_jsonl(settings.audit_log_file)
    assert records[-1]["event"] == "auth.failed"


def test_audit_events_requires_configured_api_token_even_for_local_demo(tmp_path, monkeypatch):
    settings = RbacSettings(tmp_path)
    settings.api_token = ""
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)

    client = TestClient(app)
    response = client.get("/audit/events", headers={"X-Zhifutong-Role": "auditor"})

    assert response.status_code == 401
    records = read_jsonl(settings.audit_log_file)
    assert records[-1]["event"] == "auth.failed"
    assert records[-1]["metadata"]["reason"] == "api_token_not_configured"


def test_employment_admin_can_list_files_but_cannot_query_audit_events(tmp_path, monkeypatch):
    settings = RbacSettings(tmp_path)
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)

    client = TestClient(app)
    headers = {"Authorization": "Bearer expected-token", "X-Request-ID": "rbac-denied-001"}

    files_response = client.get("/files", headers=headers)
    audit_response = client.get("/audit/events", headers=headers)

    assert files_response.status_code == 200
    assert audit_response.status_code == 403
    records = read_jsonl(settings.audit_log_file)
    assert records[-1]["event"] == "rbac.denied"
    assert records[-1]["role"] == "employment_admin"
    assert records[-1]["metadata"]["resource"] == "audit.events"


def test_auditor_can_query_sanitized_audit_events(tmp_path, monkeypatch):
    settings = RbacSettings(tmp_path)
    settings.default_role = "auditor"
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)
    write_event(
        settings.audit_log_file,
        "consult.ask",
        datetime(2026, 6, 15, 12, 0, 0),
        question="学生张三，学号202612345678，手机号13800138000",
        token="secret-token",
        upload_file_name="张三-202612345678-就业数据.xlsx",
    )

    client = TestClient(app)
    response = client.get(
        "/audit/events",
        headers={
            "Authorization": "Bearer expected-token",
            "X-Zhifutong-Role": "auditor",
            "X-Request-ID": "audit-query-001",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    serialized = json.dumps(payload, ensure_ascii=False)

    assert payload["status"] == "success"
    assert payload["count"] == 1
    assert payload["events"][0]["event"] == "consult.ask"
    assert "secret-token" not in serialized
    assert "13800138000" not in serialized
    assert "202612345678" not in serialized
    assert "张三" not in serialized
    assert "张三-202612345678-就业数据.xlsx" not in serialized
    assert payload["events"][0]["metadata"]["upload_file_name"]["suffix"] == ".xlsx"


def test_role_header_cannot_elevate_when_proxy_headers_are_not_trusted(tmp_path, monkeypatch):
    settings = RbacSettings(tmp_path)
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)

    client = TestClient(app)
    response = client.get(
        "/audit/events",
        headers={
            "Authorization": "Bearer expected-token",
            "X-Zhifutong-Role": "auditor",
        },
    )

    assert response.status_code == 403
    records = read_jsonl(settings.audit_log_file)
    assert records[-1]["event"] == "rbac.denied"
    assert records[-1]["role"] == "employment_admin"


def test_trusted_proxy_header_can_supply_auditor_role(tmp_path, monkeypatch):
    settings = RbacSettings(tmp_path)
    settings.trust_proxy_headers = True
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)

    client = TestClient(app)
    response = client.get(
        "/audit/events",
        headers={
            "Authorization": "Bearer expected-token",
            "X-Zhifutong-Role": "auditor",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "success"


def test_admin_audit_query_supports_event_filter_and_limit(tmp_path, monkeypatch):
    settings = RbacSettings(tmp_path)
    settings.default_role = "admin"
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)
    write_event(settings.audit_log_file, "files.list", datetime(2026, 6, 15, 12, 0, 0), count=1)
    write_event(settings.audit_log_file, "consult.ask", datetime(2026, 6, 15, 12, 1, 0), source_count=1)
    write_event(settings.audit_log_file, "files.list", datetime(2026, 6, 15, 12, 2, 0), count=2)

    client = TestClient(app)
    response = client.get(
        "/audit/events?event=files.list&limit=1",
        headers={
            "Authorization": "Bearer expected-token",
            "X-Zhifutong-Role": "admin",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    assert payload["limit"] == 1
    assert payload["event_filter"] == "files.list"
    assert payload["events"][0]["event"] == "files.list"
    assert payload["events"][0]["metadata"]["count"] == 2


def count_by_key(items: list[dict], key: str) -> int:
    for item in items:
        if item["key"] == key:
            return item["count"]
    return 0


def register_demo_output(settings: RbacSettings, filename: str, resource_scope: str):
    output_file = settings.output_dir / filename
    output_file.write_bytes(b"demo output")
    app_module.GENERATED_FILES[filename] = {
        "file_kind": "statistics_workbook",
        "created_by_role": "employment_admin",
        "resource_scope": resource_scope,
        "college_scope": ("计算机学院",),
    }
    return output_file


def build_scope_test_workbook() -> bytes:
    data = pd.DataFrame(
        [
            {"学院": "计算机学院", "培养层次": "本科生毕业", "就业去向": "签就业协议形式就业"},
            {"学院": "计算机学院", "培养层次": "本科生毕业", "就业去向": "待就业"},
            {"学院": "法学院", "培养层次": "硕士研究生", "就业去向": "录取研究生"},
        ]
    )
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        data.to_excel(writer, index=False)
    buffer.seek(0)
    return buffer.read()


def signed_identity_headers(
    settings: RbacSettings,
    *,
    role: str,
    resource_scope: str = "",
    college_scope=None,
    exp=None,
) -> dict[str, str]:
    expires_at = exp or (datetime.now(timezone.utc) + timedelta(minutes=60))
    payload = {
        "role": role,
        "resource_scope": resource_scope,
        "college_scope": college_scope or [],
        "exp": expires_at.isoformat(timespec="seconds").replace("+00:00", "Z"),
    }
    return security.build_signed_identity_headers(payload, settings.identity_context_secret)


def test_auditor_can_query_audit_summary_without_sensitive_values(tmp_path, monkeypatch):
    settings = RbacSettings(tmp_path)
    settings.default_role = "auditor"
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)
    now = datetime.now()
    write_event(settings.audit_log_file, "files.list", now - timedelta(days=1), count=2)
    write_event(
        settings.audit_log_file,
        "consult.ask",
        now - timedelta(days=1),
        question="学生张三，学号202612345678，手机号13800138000",
        token="secret-token",
        upload_file_name="张三-202612345678-就业数据.xlsx",
        source_count=1,
    )
    write_event(settings.audit_log_file, "auth.failed", now - timedelta(days=1), http_status=401)
    write_event(settings.audit_log_file, "old.event", now - timedelta(days=45), count=1)

    client = TestClient(app)
    response = client.get(
        "/audit/summary?window_days=30",
        headers={
            "Authorization": "Bearer expected-token",
            "X-Zhifutong-Role": "auditor",
            "X-Request-ID": "audit-summary-001",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    serialized = json.dumps(payload, ensure_ascii=False)

    assert payload["status"] == "success"
    assert payload["window_days"] == 30
    assert payload["total_events"] == 3
    assert count_by_key(payload["by_event"], "files.list") == 1
    assert count_by_key(payload["by_event"], "consult.ask") == 1
    assert count_by_key(payload["by_event"], "auth.failed") == 1
    assert count_by_key(payload["denied_events"], "auth.failed") == 1
    assert count_by_key(payload["by_status_code"], "401") == 1
    assert "old.event" not in serialized
    assert "secret-token" not in serialized
    assert "13800138000" not in serialized
    assert "202612345678" not in serialized
    assert "张三" not in serialized
    assert "张三-202612345678-就业数据.xlsx" not in serialized

    records = read_jsonl(settings.audit_log_file)
    assert records[-1]["event"] == "audit.summary.view"
    assert records[-1]["metadata"]["window_days"] == 30
    assert records[-1]["metadata"]["total_events"] == 3


def test_signed_identity_context_can_supply_auditor_role_without_trusted_proxy_headers(tmp_path, monkeypatch):
    settings = RbacSettings(tmp_path)
    settings.identity_context_secret = "signed-identity-secret-for-tests-123456"
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)

    client = TestClient(app)
    response = client.get(
        "/audit/events",
        headers={
            "Authorization": "Bearer expected-token",
            **signed_identity_headers(settings, role="auditor"),
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "success"


def test_signed_identity_context_supplies_college_and_resource_scope(tmp_path, monkeypatch):
    settings = RbacSettings(tmp_path)
    settings.identity_context_secret = "signed-identity-secret-for-tests-123456"
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)
    app_module.GENERATED_FILES.clear()

    client = TestClient(app)
    response = client.post(
        "/excel/analyze",
        headers={
            "Authorization": "Bearer expected-token",
            "X-Request-ID": "signed-context-analyze-001",
            **signed_identity_headers(
                settings,
                role="college_operator",
                resource_scope="college:computer:2026",
                college_scope=["计算机学院"],
            ),
        },
        files={
            "excel_file": (
                "signed-context.xlsx",
                BytesIO(build_scope_test_workbook()),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )

    assert response.status_code == 200
    payload = response.json()
    output_path = settings.output_dir / payload["output_filename"]
    brief_path = settings.output_dir / payload["brief_filename"]
    try:
        assert payload["data_scope"] == "college_scope"
        assert payload["authorized_colleges"] == ["计算机学院"]
        assert payload["original_rows"] == 2
        assert payload["included_rows"] == 2
        assert app_module.GENERATED_FILES[payload["output_filename"]]["resource_scope"] == "college:computer:2026"
    finally:
        if output_path.exists():
            output_path.unlink()
        if brief_path.exists():
            brief_path.unlink()
        app_module.GENERATED_FILES.clear()


def test_tampered_signed_identity_context_is_rejected(tmp_path, monkeypatch):
    settings = RbacSettings(tmp_path)
    settings.identity_context_secret = "signed-identity-secret-for-tests-123456"
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)
    headers = signed_identity_headers(settings, role="auditor")
    headers["X-Zhifutong-Identity-Signature"] = headers["X-Zhifutong-Identity-Signature"].replace("a", "b", 1)

    client = TestClient(app)
    response = client.get(
        "/audit/events",
        headers={
            "Authorization": "Bearer expected-token",
            "X-Request-ID": "signed-context-tampered-001",
            **headers,
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "身份上下文签名无效或已过期。"
    records = read_jsonl(settings.audit_log_file)
    record = records[-1]
    assert record["event"] == "auth.failed"
    assert record["metadata"]["reason"] == "signed_identity_context_invalid"
    assert record["metadata"]["identity_context_error"] == "signature_mismatch"


def test_expired_signed_identity_context_is_rejected(tmp_path, monkeypatch):
    settings = RbacSettings(tmp_path)
    settings.identity_context_secret = "signed-identity-secret-for-tests-123456"
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)

    client = TestClient(app)
    response = client.get(
        "/audit/events",
        headers={
            "Authorization": "Bearer expected-token",
            "X-Request-ID": "signed-context-expired-001",
            **signed_identity_headers(
                settings,
                role="auditor",
                exp=datetime.now(timezone.utc) - timedelta(minutes=1),
            ),
        },
    )

    assert response.status_code == 401
    records = read_jsonl(settings.audit_log_file)
    assert records[-1]["metadata"]["identity_context_error"] == "expired"


def test_identity_context_signing_cli_generates_verifiable_headers():
    secret = "signed-identity-secret-for-cli-tests-123456"
    result = subprocess.run(
        [
            sys.executable,
            "scripts/sign_identity_context.py",
            "--role",
            "auditor",
            "--subject",
            "staff-001",
            "--ttl-minutes",
            "5",
        ],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env={**os.environ, "ZHIFUTONG_IDENTITY_CONTEXT_SECRET": secret},
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert secret not in result.stdout
    output = json.loads(result.stdout)
    headers = output["headers"]
    context = security.verify_identity_context(
        headers["X-Zhifutong-Identity"],
        headers["X-Zhifutong-Identity-Signature"],
        secret,
    )
    assert context["role"] == "auditor"
    assert context["subject"] == "staff-001"


def test_employment_admin_cannot_query_audit_summary(tmp_path, monkeypatch):
    settings = RbacSettings(tmp_path)
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)

    client = TestClient(app)
    response = client.get(
        "/audit/summary",
        headers={
            "Authorization": "Bearer expected-token",
            "X-Request-ID": "audit-summary-denied-001",
        },
    )

    assert response.status_code == 403
    records = read_jsonl(settings.audit_log_file)
    assert records[-1]["event"] == "rbac.denied"
    assert records[-1]["metadata"]["resource"] == "audit.summary"


def test_college_operator_cannot_generate_full_employment_analysis(tmp_path, monkeypatch):
    settings = RbacSettings(tmp_path)
    settings.default_role = "college_operator"
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)

    client = TestClient(app)
    response = client.post(
        "/excel/analyze",
        headers={
            "Authorization": "Bearer expected-token",
            "X-Zhifutong-Role": "college_operator",
            "X-Request-ID": "college-analyze-denied-001",
        },
    )

    assert response.status_code == 403
    records = read_jsonl(settings.audit_log_file)
    assert records[-1]["event"] == "rbac.denied"
    assert records[-1]["metadata"]["resource"] == "excel.analyze"


def test_college_operator_file_access_requires_matching_resource_scope(tmp_path, monkeypatch):
    settings = RbacSettings(tmp_path)
    settings.default_role = "college_operator"
    settings.trust_proxy_headers = True
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)
    app_module.GENERATED_FILES.clear()
    filename = "毕业去向正式统计_20260615_120000_scope.xlsx"
    register_demo_output(settings, filename, "college:computer:2026")

    client = TestClient(app)
    base_headers = {
        "Authorization": "Bearer expected-token",
        "X-Zhifutong-Role": "college_operator",
    }
    denied = client.get(
        f"/download/{filename}",
        headers={
            **base_headers,
            "X-Zhifutong-Resource-Scope": "college:law:2026",
            "X-Request-ID": "college-download-denied-001",
        },
    )
    hidden_list = client.get(
        "/files",
        headers={
            **base_headers,
            "X-Zhifutong-Resource-Scope": "college:law:2026",
        },
    )
    visible_list = client.get(
        "/files",
        headers={
            **base_headers,
            "X-Zhifutong-Resource-Scope": "college:computer:2026",
        },
    )
    allowed = client.get(
        f"/download/{filename}",
        headers={
            **base_headers,
            "X-Zhifutong-Resource-Scope": "college:computer:2026",
        },
    )

    assert denied.status_code == 403
    assert denied.json()["message"] == "当前角色无权访问该输出文件。"
    assert denied.json()["error_code"] == "RBAC_SCOPE_DENIED"
    assert hidden_list.status_code == 200
    assert hidden_list.json()["scope"] == "resource_scope"
    assert hidden_list.json()["count"] == 0
    assert visible_list.status_code == 200
    assert visible_list.json()["scope"] == "resource_scope"
    assert visible_list.json()["count"] == 1
    assert visible_list.json()["files"][0]["filename"] == filename
    assert visible_list.json()["files"][0]["display_name"] == "统计表 Excel（2026-06-15 12:00）"
    assert visible_list.json()["files"][0]["file_kind"] == "statistics_workbook"
    assert visible_list.json()["files"][0]["file_kind_label"] == "统计表 Excel"
    assert visible_list.json()["files"][0]["scope_summary"] == "计算机学院 · college:computer:2026"
    assert allowed.status_code == 200

    records = read_jsonl(settings.audit_log_file)
    denied_record = next(
        record for record in records
        if record.get("request_id") == "college-download-denied-001"
    )
    serialized = json.dumps(denied_record, ensure_ascii=False)
    assert denied_record["event"] == "rbac.denied"
    assert denied_record["metadata"]["resource"] == "download.file"
    assert "college:law:2026" not in serialized
    assert denied_record["metadata"]["request_resource_scope"]["present"] is True


def test_file_resource_scope_registry_restores_access_after_restart(tmp_path, monkeypatch):
    settings = RbacSettings(tmp_path)
    settings.default_role = "college_operator"
    settings.trust_proxy_headers = True
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)
    app_module.GENERATED_FILES.clear()
    filename = "毕业去向正式统计_20260615_121500_registry.xlsx"
    register_demo_output(settings, filename, "college:computer:2026")
    save_generated_file_registry(settings.output_dir, app_module.GENERATED_FILES)
    app_module.GENERATED_FILES.clear()

    client = TestClient(app)
    headers = {
        "Authorization": "Bearer expected-token",
        "X-Zhifutong-Role": "college_operator",
        "X-Zhifutong-Resource-Scope": "college:computer:2026",
    }

    visible_list = client.get("/files", headers=headers)
    allowed = client.get(f"/download/{filename}", headers=headers)

    assert visible_list.status_code == 200
    assert visible_list.json()["count"] == 1
    assert visible_list.json()["files"][0]["filename"] == filename
    assert allowed.status_code == 200
    assert app_module.GENERATED_FILES[filename]["resource_scope"] == "college:computer:2026"
    assert app_module.GENERATED_FILES[filename]["college_scope"] == ("计算机学院",)


def test_file_resource_scope_registry_prunes_missing_outputs(tmp_path, monkeypatch):
    settings = RbacSettings(tmp_path)
    settings.default_role = "college_operator"
    settings.trust_proxy_headers = True
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)
    app_module.GENERATED_FILES.clear()
    visible_filename = "毕业去向正式统计_20260615_122000_visible.xlsx"
    stale_filename = "毕业去向正式统计_20260615_122000_stale.xlsx"
    register_demo_output(settings, visible_filename, "college:computer:2026")
    save_generated_file_registry(
        settings.output_dir,
        {
            visible_filename: app_module.GENERATED_FILES[visible_filename],
            stale_filename: {
                "file_kind": "statistics_workbook",
                "created_by_role": "college_operator",
                "resource_scope": "college:computer:2026",
                "college_scope": ("计算机学院",),
            },
        },
    )
    app_module.GENERATED_FILES.clear()

    client = TestClient(app)
    response = client.get(
        "/files",
        headers={
            "Authorization": "Bearer expected-token",
            "X-Zhifutong-Role": "college_operator",
            "X-Zhifutong-Resource-Scope": "college:computer:2026",
        },
    )

    assert response.status_code == 200
    assert [item["filename"] for item in response.json()["files"]] == [visible_filename]
    registry = load_generated_file_registry(settings.output_dir)
    assert set(registry) == {visible_filename}
    assert set(app_module.GENERATED_FILES) == {visible_filename}


def test_college_operator_analyze_filters_rows_to_authorized_college_scope(tmp_path, monkeypatch):
    settings = RbacSettings(tmp_path)
    settings.default_role = "college_operator"
    settings.trust_proxy_headers = True
    monkeypatch.setattr(security, "settings", settings)
    monkeypatch.setattr(app_module, "settings", settings)
    app_module.GENERATED_FILES.clear()

    client = TestClient(app)
    response = client.post(
        "/excel/analyze",
        params={"college_scope": "计算机学院"},
        headers={
            "Authorization": "Bearer expected-token",
            "X-Zhifutong-Role": "college_operator",
            "X-Zhifutong-Resource-Scope": "college:computer:2026",
            "X-Request-ID": "college-scope-analyze-001",
        },
        files={
            "excel_file": (
                "scoped-employment.xlsx",
                BytesIO(build_scope_test_workbook()),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )

    assert response.status_code == 200
    payload = response.json()
    output_path = settings.output_dir / payload["output_filename"]
    brief_path = settings.output_dir / payload["brief_filename"]
    try:
        assert payload["data_scope"] == "college_scope"
        assert payload["scope_limited"] is True
        assert payload["authorized_colleges"] == ["计算机学院"]
        assert payload["original_rows"] == 2
        assert payload["included_rows"] == 2
        assert payload["college_count"] == 1
        assert payload["total_count"] == 2
        assert {row["学院名称"] for row in payload["top_unimplemented"]} == {"计算机学院"}

        generated_metadata = app_module.GENERATED_FILES[payload["output_filename"]]
        assert generated_metadata["resource_scope"] == "college:computer:2026"
        assert generated_metadata["college_scope"] == ("计算机学院",)

        college_summary = pd.read_excel(output_path, sheet_name="学院汇总")
        detail = pd.read_excel(output_path, sheet_name="脱敏明细_含分类")
        assert set(college_summary["学院名称"]) == {"计算机学院"}
        assert set(detail["学院名称"]) == {"计算机学院"}

        download = client.get(
            f"/download/{payload['output_filename']}",
            headers={
                "Authorization": "Bearer expected-token",
                "X-Zhifutong-Role": "college_operator",
                "X-Zhifutong-Resource-Scope": "college:computer:2026",
            },
        )
        assert download.status_code == 200
    finally:
        if output_path.exists():
            output_path.unlink()
        if brief_path.exists():
            brief_path.unlink()
        app_module.GENERATED_FILES.clear()

    records = read_jsonl(settings.audit_log_file)
    success_record = next(
        record for record in records
        if record.get("request_id") == "college-scope-analyze-001"
        and record.get("event") == "excel.analyze.success"
    )
    serialized = json.dumps(success_record, ensure_ascii=False)
    assert success_record["metadata"]["data_scope"] == "college_scope"
    assert success_record["metadata"]["scoped_row_count"] == 2
    assert success_record["metadata"]["authorized_college_count"] == 1
    assert "college:computer:2026" not in serialized


def test_cleanup_expired_audit_events_keeps_recent_valid_lines(tmp_path, monkeypatch):
    settings = RbacSettings(tmp_path)
    settings.audit_retention_days = 30
    monkeypatch.setattr(security, "settings", settings)

    now = datetime(2026, 6, 15, 12, 0, 0)
    write_event(settings.audit_log_file, "old.event", now - timedelta(days=31), count=1)
    settings.audit_log_file.write_text(
        settings.audit_log_file.read_text(encoding="utf-8") + "not json\n",
        encoding="utf-8",
    )
    write_event(settings.audit_log_file, "new.event", now - timedelta(days=2), count=2)

    removed = cleanup_expired_audit_events(now=now)
    records = read_jsonl(settings.audit_log_file)

    assert removed == 2
    assert len(records) == 1
    assert records[0]["event"] == "new.event"
    assert records[0]["metadata"]["count"] == 2
