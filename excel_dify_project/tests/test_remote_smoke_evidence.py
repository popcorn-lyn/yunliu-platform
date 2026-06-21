import importlib.util
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Optional


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "record_remote_smoke_evidence.py"
TEMPLATE_PATH = REPO_ROOT / "docs" / "platform" / "evidence_template.json"
REMOTE_BASE_URL = "https://zhifutong-demo.dlut.edu.cn"


def load_record_module():
    spec = importlib.util.spec_from_file_location("record_remote_smoke_evidence", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def git_short_sha() -> str:
    result = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=REPO_ROOT,
        check=True,
        text=True,
        stdout=subprocess.PIPE,
    )
    return result.stdout.strip()


def pending_evidence(tmp_path: Path, *, repo_commit: Optional[str] = None) -> Path:
    evidence_dir = tmp_path / "platform_evidence"
    evidence_dir.mkdir()
    evidence = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
    evidence["agent"].update(
        {
            "platform_app_id": "app-demo",
            "configured_by": "team",
            "configured_at": "2026-06-20T20:00:00+08:00",
            "repo_commit": repo_commit if repo_commit is not None else git_short_sha(),
        }
    )
    evidence_path = evidence_dir / "evidence.json"
    evidence_path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    return evidence_path


def remote_smoke_report(tmp_path: Path, *, overall_status: str = "ready") -> Path:
    checks = [
        {"id": "healthz", "label": "/healthz 存活探针", "status": "pass", "details": {}},
        {"id": "readyz", "label": "/readyz 就绪探针", "status": "pass", "details": {}},
        {"id": "frontend_app", "label": "/app/ Vue 工作台入口", "status": "pass", "details": {}},
        {"id": "frontend_assets", "label": "/app/ 引用资源可访问", "status": "pass", "details": {}},
        {
            "id": "api_status",
            "label": "/api/status 服务状态",
            "status": "pass",
            "details": {
                "api_auth_enabled": True,
                "signed_identity_context_enabled": True,
                "historical_outputs_exposed": False,
                "output_ttl_hours": 24,
                "audit_retention_days": 30,
                "raw_detail_export_enabled": False,
            },
        },
        {"id": "demo_status", "label": "/demo/status 演示能力", "status": "pass", "details": {}},
        {
            "id": "audit_events_requires_auditor",
            "label": "/audit/events 审计明细需审计身份",
            "status": "pass",
            "details": {
                "identity_secret_configured": True,
                "non_auditor_status_code": 403,
                "auditor_status_code": 200,
                "limit": 1,
                "returned_count": 1,
                "has_events_array": True,
                "sensitive_finding_count": 0,
                "sensitive_finding_types": [],
            },
        },
        {
            "id": "audit_summary_requires_auditor",
            "label": "/audit/summary 审计汇总需审计身份",
            "status": "pass",
            "details": {
                "identity_secret_configured": True,
                "non_auditor_status_code": 403,
                "auditor_status_code": 200,
                "window_days": 7,
                "total_events": 3,
                "aggregate_fields": [
                    "by_event",
                    "by_status_code",
                    "by_actor",
                    "by_role",
                    "top_paths",
                    "denied_events",
                ],
            },
        },
        {"id": "employment_analyze", "label": "/excel/analyze 就业数据分析插件", "status": "pass", "details": {}},
        {"id": "notice_generate", "label": "/notice/generate 通知生成插件", "status": "pass", "details": {}},
        {
            "id": "notice_sensitive_redaction",
            "label": "/notice/generate 通知敏感输入脱敏",
            "status": "pass",
            "details": {
                "status_code": 200,
                "contains_sensitive_data": True,
                "redacted_fields": ["phone", "student_id"],
                "sensitive_finding_count": 0,
                "sensitive_finding_types": [],
            },
        },
        {"id": "consult_ask", "label": "/consult/ask 咨询问答插件", "status": "pass", "details": {}},
        {
            "id": "consult_sensitive_redaction",
            "label": "/consult/ask 咨询敏感输入脱敏",
            "status": "pass",
            "details": {
                "status_code": 200,
                "contains_sensitive_data": True,
                "redacted_fields": ["phone", "student_id"],
                "sensitive_finding_count": 0,
                "sensitive_finding_types": [],
            },
        },
        {
            "id": "protected_endpoints_require_token",
            "label": "受保护插件拒绝无 token 请求",
            "status": "pass",
            "details": {
                "status_codes": {
                    "employment_analyze": 401,
                    "notice_generate": 401,
                    "consult_ask": 401,
                }
            },
        },
        {
            "id": "operational_surfaces_require_token",
            "label": "运维和接口文档入口拒绝无 token 请求",
            "status": "pass",
            "details": {
                "status_codes": {
                    "files": 401,
                    "docs": 401,
                    "redoc": 401,
                    "openapi_json": 401,
                }
            },
        },
        {
            "id": "download_endpoint_requires_token",
            "label": "生成文件下载入口拒绝无 token 请求",
            "status": "pass",
            "details": {
                "download_path": "/download/safe.xlsx",
                "status_code": 401,
            },
        },
        {
            "id": "download_endpoint_allows_token",
            "label": "生成文件下载入口允许 token 请求",
            "status": "pass",
            "details": {
                "download_path": "/download/safe.xlsx",
                "status_code": 200,
                "content_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "byte_count": 8,
                "xlsx_zip_header": True,
            },
        },
    ]
    if overall_status == "ready_with_warnings":
        checks.insert(0, {"id": "public_https", "label": "公开平台回调地址应使用 HTTPS", "status": "warn", "details": {}})
    if overall_status == "failed":
        next(item for item in checks if item["id"] == "employment_analyze")["status"] = "fail"
    report = {
        "schema_version": "zhifutong.remote_platform_smoke.v1",
        "generated_at": "2026-06-20T20:00:00+00:00",
        "base_url": REMOTE_BASE_URL,
        "overall_status": overall_status,
        "checks": checks,
    }
    path = tmp_path / f"remote_smoke_{overall_status}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def remote_case(data: dict) -> dict:
    return {
        item["id"]: item
        for item in data["acceptance_cases"]
    }["remote_plugin_chain_and_final_gate"]


def test_record_remote_smoke_evidence_archives_report_and_updates_case(tmp_path):
    recorder = load_record_module()
    evidence = pending_evidence(tmp_path)
    remote_report = remote_smoke_report(tmp_path)

    result = recorder.record_remote_smoke_evidence(evidence_path=evidence, remote_smoke=remote_report)

    archived = evidence.parent / "reports" / "remote_smoke.json"
    assert archived.is_file()
    assert result["target"] == str(archived)
    expected_sha = hashlib.sha256(remote_report.read_bytes()).hexdigest()
    assert result["remote_smoke_generated_at"] == "2026-06-20T20:00:00+00:00"
    assert result["remote_smoke_sha256"] == expected_sha
    data = json.loads(evidence.read_text(encoding="utf-8"))
    case = remote_case(data)
    assert case["status"] == "passed"
    assert "reports/remote_smoke.json" in case["evidence_files"]
    assert "overall_status=ready" in case["notes"]
    assert "generated_at=2026-06-20T20:00:00+00:00" in case["notes"]
    assert f"sha256={expected_sha}" in case["notes"]
    assert data["agent"]["backend_base_url"] == REMOTE_BASE_URL
    assert "Bearer " not in archived.read_text(encoding="utf-8")


def test_record_remote_smoke_evidence_rejects_failed_report(tmp_path):
    recorder = load_record_module()
    evidence = pending_evidence(tmp_path)
    remote_report = remote_smoke_report(tmp_path, overall_status="failed")

    try:
        recorder.record_remote_smoke_evidence(evidence_path=evidence, remote_smoke=remote_report)
    except RuntimeError as exc:
        assert "must be ready" in str(exc)
    else:
        raise AssertionError("failed remote smoke report must not be recorded")


def test_record_remote_smoke_evidence_rejects_warning_report(tmp_path):
    recorder = load_record_module()
    evidence = pending_evidence(tmp_path)
    remote_report = remote_smoke_report(tmp_path, overall_status="ready_with_warnings")

    try:
        recorder.record_remote_smoke_evidence(evidence_path=evidence, remote_smoke=remote_report)
    except RuntimeError as exc:
        assert "must be ready" in str(exc)
    else:
        raise AssertionError("warning remote smoke report must not be recorded")


def test_record_remote_smoke_evidence_rejects_legacy_report_without_frontend_checks(tmp_path):
    recorder = load_record_module()
    evidence = pending_evidence(tmp_path)
    remote_report = remote_smoke_report(tmp_path)
    data = json.loads(remote_report.read_text(encoding="utf-8"))
    data["checks"] = [item for item in data["checks"] if item["id"] != "frontend_app"]
    remote_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        recorder.record_remote_smoke_evidence(evidence_path=evidence, remote_smoke=remote_report)
    except RuntimeError as exc:
        assert "missing required checks" in str(exc)
        assert "frontend_app" in str(exc)
    else:
        raise AssertionError("legacy remote smoke report must not be recorded")


def test_record_remote_smoke_evidence_rejects_stale_repo_commit(tmp_path):
    recorder = load_record_module()
    evidence = pending_evidence(tmp_path, repo_commit="0000000")
    remote_report = remote_smoke_report(tmp_path)

    try:
        recorder.record_remote_smoke_evidence(evidence_path=evidence, remote_smoke=remote_report)
    except RuntimeError as exc:
        assert "agent.repo_commit must match the current Git HEAD" in str(exc)
    else:
        raise AssertionError("remote smoke evidence must not be recorded for stale repo commits")

    assert not (evidence.parent / "reports" / "remote_smoke.json").exists()
    data = json.loads(evidence.read_text(encoding="utf-8"))
    assert remote_case(data)["status"] == "pending"


def test_record_remote_smoke_evidence_rejects_placeholder_base_url(tmp_path):
    recorder = load_record_module()
    evidence = pending_evidence(tmp_path)
    remote_report = remote_smoke_report(tmp_path)
    data = json.loads(remote_report.read_text(encoding="utf-8"))
    data["base_url"] = "https://your-demo-domain.example"
    remote_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        recorder.record_remote_smoke_evidence(evidence_path=evidence, remote_smoke=remote_report)
    except RuntimeError as exc:
        assert "real backend URL, not a placeholder" in str(exc)
    else:
        raise AssertionError("remote smoke evidence must not archive placeholder backend URLs")

    assert not (evidence.parent / "reports" / "remote_smoke.json").exists()
    evidence_data = json.loads(evidence.read_text(encoding="utf-8"))
    assert not evidence_data["agent"].get("backend_base_url")
    assert remote_case(evidence_data)["status"] == "pending"


def test_record_remote_smoke_evidence_rejects_localhost_base_url(tmp_path):
    recorder = load_record_module()
    evidence = pending_evidence(tmp_path)
    remote_report = remote_smoke_report(tmp_path)
    data = json.loads(remote_report.read_text(encoding="utf-8"))
    data["base_url"] = "https://[::1]:8010"
    remote_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        recorder.record_remote_smoke_evidence(evidence_path=evidence, remote_smoke=remote_report)
    except RuntimeError as exc:
        assert "must not point to localhost or loopback addresses" in str(exc)
    else:
        raise AssertionError("remote smoke evidence must not archive localhost backend URLs")

    assert not (evidence.parent / "reports" / "remote_smoke.json").exists()
    evidence_data = json.loads(evidence.read_text(encoding="utf-8"))
    assert not evidence_data["agent"].get("backend_base_url")
    assert remote_case(evidence_data)["status"] == "pending"


def test_record_remote_smoke_evidence_rejects_backend_base_url_mismatch(tmp_path):
    recorder = load_record_module()
    evidence = pending_evidence(tmp_path)
    data = json.loads(evidence.read_text(encoding="utf-8"))
    data["agent"]["backend_base_url"] = "https://different-demo.dlut.edu.cn"
    evidence.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    remote_report = remote_smoke_report(tmp_path)

    try:
        recorder.record_remote_smoke_evidence(evidence_path=evidence, remote_smoke=remote_report)
    except RuntimeError as exc:
        assert "agent.backend_base_url must match remote smoke report base_url" in str(exc)
    else:
        raise AssertionError("remote smoke evidence must not be recorded for a mismatched backend URL")

    assert not (evidence.parent / "reports" / "remote_smoke.json").exists()


def test_record_remote_smoke_evidence_requires_resolvable_git_head(tmp_path, monkeypatch):
    recorder = load_record_module()
    evidence = pending_evidence(tmp_path)
    remote_report = remote_smoke_report(tmp_path)
    monkeypatch.setattr(recorder, "git_head_commit", lambda: "")

    try:
        recorder.record_remote_smoke_evidence(evidence_path=evidence, remote_smoke=remote_report)
    except RuntimeError as exc:
        assert "current Git HEAD must be resolved" in str(exc)
    else:
        raise AssertionError("remote smoke evidence must not be recorded without a resolvable Git HEAD")

    assert not (evidence.parent / "reports" / "remote_smoke.json").exists()
    data = json.loads(evidence.read_text(encoding="utf-8"))
    assert remote_case(data)["status"] == "pending"


def test_record_remote_smoke_evidence_requires_force_for_different_existing_report(tmp_path):
    recorder = load_record_module()
    evidence = pending_evidence(tmp_path)
    remote_report = remote_smoke_report(tmp_path)
    archived = evidence.parent / "reports" / "remote_smoke.json"
    archived.parent.mkdir()
    archived.write_text('{"existing": true}\n', encoding="utf-8")

    try:
        recorder.record_remote_smoke_evidence(evidence_path=evidence, remote_smoke=remote_report)
    except FileExistsError as exc:
        assert "--force" in str(exc)
    else:
        raise AssertionError("existing archived report must require --force")

    result = recorder.record_remote_smoke_evidence(evidence_path=evidence, remote_smoke=remote_report, force=True)
    assert result["remote_case_status"] == "passed"


def test_record_remote_smoke_evidence_rejects_noncanonical_target_without_mutation(tmp_path):
    recorder = load_record_module()
    evidence = pending_evidence(tmp_path)
    remote_report = remote_smoke_report(tmp_path)

    try:
        recorder.record_remote_smoke_evidence(
            evidence_path=evidence,
            remote_smoke=remote_report,
            target_relative="reports/manual_remote_smoke.json",
        )
    except RuntimeError as exc:
        assert "target must be reports/remote_smoke.json" in str(exc)
    else:
        raise AssertionError("remote smoke evidence must use the canonical archive path")

    data = json.loads(evidence.read_text(encoding="utf-8"))
    case = remote_case(data)
    assert case["status"] == "pending"
    assert "reports/manual_remote_smoke.json" not in case["evidence_files"]
    assert not (evidence.parent / "reports" / "manual_remote_smoke.json").exists()


def test_record_remote_smoke_evidence_cli(tmp_path):
    evidence = pending_evidence(tmp_path)
    remote_report = remote_smoke_report(tmp_path)

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_PATH),
            "--evidence",
            str(evidence),
            "--remote-smoke",
            str(remote_report),
        ],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Remote smoke evidence recorded" in result.stdout
    assert "remote smoke generated_at: 2026-06-20T20:00:00+00:00" in result.stdout
    assert "remote smoke sha256: " in result.stdout
    assert (evidence.parent / "reports" / "remote_smoke.json").is_file()
