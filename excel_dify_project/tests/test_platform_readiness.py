import importlib.util
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from image_fixtures import png_screenshot


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "platform_readiness.py"
TEMPLATE_PATH = REPO_ROOT / "docs" / "platform" / "evidence_template.json"
REMOTE_BASE_URL = "https://zhifutong-demo.dlut.edu.cn"
FAKE_SCREENSHOT = png_screenshot()


def load_readiness_module():
    spec = importlib.util.spec_from_file_location("platform_readiness", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def section_by_id(report: dict, section_id: str) -> dict:
    return {section["id"]: section for section in report["sections"]}[section_id]


def check_by_id(section: dict, check_id: str) -> dict:
    return {check["id"]: check for check in section["checks"]}[check_id]


def action_by_id(report: dict, action_id: str) -> dict:
    return {action["id"]: action for action in report["next_actions"]}[action_id]


def git_short_sha() -> str:
    result = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=REPO_ROOT,
        check=True,
        text=True,
        stdout=subprocess.PIPE,
    )
    return result.stdout.strip()


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def remote_smoke_payload(*, overall_status: str = "ready") -> dict:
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
    return {
        "schema_version": "zhifutong.remote_platform_smoke.v1",
        "generated_at": "2026-06-20T20:00:00+00:00",
        "base_url": REMOTE_BASE_URL,
        "overall_status": overall_status,
        "checks": checks,
    }


def complete_evidence(tmp_path: Path) -> Path:
    evidence_dir = tmp_path / "platform_evidence"
    data = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
    data["agent"].update(
        {
            "platform_app_id": "app-demo",
            "backend_base_url": REMOTE_BASE_URL,
            "configured_by": "team",
            "configured_at": "2026-06-20T20:00:00+08:00",
            "repo_commit": git_short_sha(),
        }
    )
    data["security_confirmations"] = {
        key: True for key in data["security_confirmations"]
    }

    for section_name in ("configuration_evidence", "acceptance_cases"):
        for item in data[section_name]:
            item["status"] = "passed"
            item["notes"] = "已使用脱敏样例完成。"
            for relative_path in item["evidence_files"]:
                path = evidence_dir / relative_path
                path.parent.mkdir(parents=True, exist_ok=True)
                if relative_path.startswith("screenshots/"):
                    path.write_bytes(FAKE_SCREENSHOT)
                elif relative_path == "reports/remote_smoke.json":
                    path.write_text(
                        json.dumps(remote_smoke_payload(), ensure_ascii=False, indent=2),
                        encoding="utf-8",
                    )
                else:
                    path.write_text('{"status":"ready"}\n', encoding="utf-8")

    remote_report = evidence_dir / "reports" / "remote_smoke.json"
    remote_payload = json.loads(remote_report.read_text(encoding="utf-8"))
    remote_case = {
        item["id"]: item for item in data["acceptance_cases"]
    }["remote_plugin_chain_and_final_gate"]
    remote_case["notes"] = (
        "远程冒烟已归档；"
        f"overall_status={remote_payload['overall_status']}; "
        f"generated_at={remote_payload['generated_at']}; "
        f"check_count={len(remote_payload['checks'])}; "
        f"base_url={remote_payload['base_url']}; "
        f"sha256={file_sha256(remote_report)}"
    )

    evidence_path = evidence_dir / "evidence.json"
    evidence_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return evidence_path


def remote_smoke_report(tmp_path: Path, *, overall_status: str = "ready") -> Path:
    report = remote_smoke_payload(overall_status=overall_status)
    report_path = tmp_path / "remote_smoke.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report_path


def test_platform_readiness_report_marks_platform_evidence_pending():
    readiness = load_readiness_module()

    report = readiness.build_readiness_report()

    assert report["overall_status"] == "repo_ready_platform_pending"
    assert section_by_id(report, "delivery_materials")["status"] == "pass"
    platform_assets = section_by_id(report, "platform_assets")
    assert platform_assets["status"] == "pass"
    assert check_by_id(platform_assets, "frontend_dist_valid")["status"] == "pass"
    assert check_by_id(platform_assets, "training_alignment_valid")["status"] == "pass"
    assert check_by_id(platform_assets, "product_acceptance_matrix_valid")["status"] == "pass"
    assert check_by_id(platform_assets, "platform_contract_valid")["status"] == "pass"
    assert check_by_id(platform_assets, "platform_operator_pack_valid")["status"] == "pass"
    assert check_by_id(platform_assets, "policy_sources_ready")["status"] == "pass"
    assert check_by_id(platform_assets, "workflow_blueprint_valid")["status"] == "pass"
    assert section_by_id(report, "api_smoke")["status"] == "pass"
    assert section_by_id(report, "remote_platform_smoke")["status"] == "manual_required"
    assert section_by_id(report, "platform_evidence")["status"] == "manual_required"
    assert [action["id"] for action in report["next_actions"]] == [
        "deploy_backend_https",
        "run_remote_smoke",
        "complete_platform_evidence",
        "archive_remote_smoke",
        "run_final_readiness_and_gate",
    ]
    assert action_by_id(report, "deploy_backend_https")["status"] == "manual_required"
    assert "audit_deployment_config.py --profile platform" in action_by_id(report, "deploy_backend_https")["commands"][0]
    assert "remote_platform_smoke.py" in action_by_id(report, "run_remote_smoke")["commands"][0]
    assert action_by_id(report, "archive_remote_smoke")["blocked_by"] == [
        "run_remote_smoke",
        "complete_platform_evidence",
    ]
    assert action_by_id(report, "run_final_readiness_and_gate")["status"] == "blocked"
    assert action_by_id(report, "run_final_readiness_and_gate")["blocked_by"] == [
        "run_remote_smoke",
        "complete_platform_evidence",
        "archive_remote_smoke",
    ]
    release_safety = section_by_id(report, "release_safety")
    assert check_by_id(release_safety, "env_template_valid")["status"] == "pass"
    assert check_by_id(release_safety, "deployment_config_audit")["status"] == "pass"


def test_platform_readiness_policy_sources_check_requires_real_sources(tmp_path):
    readiness = load_readiness_module()
    missing_check = readiness.check_policy_sources(tmp_path / "missing.json", tmp_path / "policies")
    template_path = tmp_path / "policy_sources.template.json"
    template_path.write_text(
        json.dumps(
            {
                "sources": [
                    {
                        "名称": "示例：政策来源",
                        "列表页URL": "https://example.edu.cn/policies/",
                        "文件类型": ["html"],
                        "启用": True,
                        "更新频率": "weekly",
                        "访问要求": "public",
                        "个人信息规则": "只抓公开政策，不抓取含真实学生个人信息的材料。",
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    template_check = readiness.check_policy_sources(template_path, tmp_path / "policies")

    assert missing_check["status"] == "fail"
    assert missing_check["details"]["overall_status"] == "invalid_sources"
    assert template_check["status"] == "fail"
    assert template_check["details"]["overall_status"] == "template_only"


def test_platform_readiness_requires_final_evidence_when_requested():
    readiness = load_readiness_module()

    report = readiness.build_readiness_report(require_evidence=True)

    assert report["overall_status"] == "failed"
    assert section_by_id(report, "platform_evidence")["status"] == "fail"
    repair_action = action_by_id(report, "repair_failed_checks")
    assert repair_action["status"] == "required"
    assert "platform_evidence:platform_evidence_pending" in repair_action["details"]["failed_checks"]
    assert "final_product_gate.py" not in json.dumps(report["next_actions"], ensure_ascii=False)


def test_platform_readiness_requires_remote_smoke_when_requested(tmp_path):
    readiness = load_readiness_module()
    evidence = complete_evidence(tmp_path)

    report = readiness.build_readiness_report(
        evidence=evidence,
        require_evidence=True,
        require_remote_smoke=True,
    )

    assert report["overall_status"] == "failed"
    assert section_by_id(report, "remote_platform_smoke")["status"] == "fail"


def test_platform_readiness_accepts_complete_evidence(tmp_path):
    readiness = load_readiness_module()
    evidence = complete_evidence(tmp_path)
    remote_report = remote_smoke_report(tmp_path)

    report = readiness.build_readiness_report(evidence=evidence, remote_smoke=remote_report)

    evidence_section = section_by_id(report, "platform_evidence")
    assert evidence_section["status"] == "pass"
    assert evidence_section["checks"][0]["details"]["evidence_file_count"] == 16
    assert section_by_id(report, "remote_platform_smoke")["status"] == "pass"
    consistency_section = section_by_id(report, "remote_smoke_consistency")
    assert consistency_section["status"] == "pass"
    assert check_by_id(consistency_section, "remote_smoke_attachment_match")["details"]["sha256_match"] is True
    assert report["overall_status"] in {"ready", "ready_with_warnings"}
    if report["overall_status"] == "ready":
        final_action = action_by_id(report, "run_final_product_gate")
        assert final_action["status"] == "ready"
        assert "final_product_gate.py" in final_action["commands"][0]
        assert str(evidence) in final_action["commands"][0]
        assert str(remote_report) in final_action["commands"][0]


def test_platform_readiness_rejects_remote_smoke_warning_mismatch(tmp_path):
    readiness = load_readiness_module()
    evidence = complete_evidence(tmp_path)
    remote_report = remote_smoke_report(tmp_path, overall_status="ready_with_warnings")

    report = readiness.build_readiness_report(evidence=evidence, remote_smoke=remote_report)

    assert section_by_id(report, "remote_platform_smoke")["status"] == "warn"
    assert section_by_id(report, "remote_smoke_consistency")["status"] == "fail"
    assert report["overall_status"] == "failed"


def test_platform_readiness_rejects_mismatched_archived_remote_smoke(tmp_path):
    readiness = load_readiness_module()
    evidence = complete_evidence(tmp_path)
    remote_report = remote_smoke_report(tmp_path)
    data = json.loads(remote_report.read_text(encoding="utf-8"))
    data["base_url"] = "https://different-demo.dlut.edu.cn"
    remote_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    report = readiness.build_readiness_report(evidence=evidence, remote_smoke=remote_report)

    consistency_section = section_by_id(report, "remote_smoke_consistency")
    details = check_by_id(consistency_section, "remote_smoke_attachment_match")["details"]
    assert report["overall_status"] == "failed"
    assert consistency_section["status"] == "fail"
    assert details["sha256_match"] is False
    assert "--remote-smoke must match platform evidence reports/remote_smoke.json" in details["errors"]


def test_platform_readiness_rejects_failed_remote_smoke(tmp_path):
    readiness = load_readiness_module()
    evidence = complete_evidence(tmp_path)
    remote_report = remote_smoke_report(tmp_path, overall_status="failed")

    report = readiness.build_readiness_report(evidence=evidence, remote_smoke=remote_report)

    remote_section = section_by_id(report, "remote_platform_smoke")
    assert report["overall_status"] == "failed"
    assert remote_section["status"] == "fail"
    assert "employment_analyze" in remote_section["checks"][0]["details"]["failed_ids"]


def test_platform_readiness_rejects_ready_remote_smoke_http_base_url(tmp_path):
    readiness = load_readiness_module()
    remote_report = remote_smoke_report(tmp_path)
    data = json.loads(remote_report.read_text(encoding="utf-8"))
    data["base_url"] = "http://zhifutong-demo.dlut.edu.cn"
    remote_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    report = readiness.build_readiness_report(remote_smoke=remote_report)

    remote_section = section_by_id(report, "remote_platform_smoke")
    details = check_by_id(remote_section, "remote_smoke_valid")["details"]
    assert report["overall_status"] == "failed"
    assert remote_section["status"] == "fail"
    assert "remote smoke report base_url must use HTTPS before final packaging" in details["errors"]


def test_platform_readiness_rejects_placeholder_remote_smoke_base_url(tmp_path):
    readiness = load_readiness_module()
    remote_report = remote_smoke_report(tmp_path)
    data = json.loads(remote_report.read_text(encoding="utf-8"))
    data["base_url"] = "https://your-demo-domain.example"
    remote_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    report = readiness.build_readiness_report(remote_smoke=remote_report)

    remote_section = section_by_id(report, "remote_platform_smoke")
    details = check_by_id(remote_section, "remote_smoke_valid")["details"]
    assert report["overall_status"] == "failed"
    assert remote_section["status"] == "fail"
    assert "remote smoke report base_url must be a real backend URL, not a placeholder" in details["errors"]


def test_platform_readiness_rejects_localhost_remote_smoke_base_url(tmp_path):
    readiness = load_readiness_module()
    remote_report = remote_smoke_report(tmp_path)
    data = json.loads(remote_report.read_text(encoding="utf-8"))
    data["base_url"] = "https://localhost:8010"
    remote_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    report = readiness.build_readiness_report(remote_smoke=remote_report)

    remote_section = section_by_id(report, "remote_platform_smoke")
    details = check_by_id(remote_section, "remote_smoke_valid")["details"]
    assert report["overall_status"] == "failed"
    assert remote_section["status"] == "fail"
    assert "remote smoke report base_url must not point to localhost or loopback addresses" in details["errors"]


def test_platform_readiness_rejects_remote_smoke_without_api_auth(tmp_path):
    readiness = load_readiness_module()
    remote_report = remote_smoke_report(tmp_path)
    data = json.loads(remote_report.read_text(encoding="utf-8"))
    api_status = next(item for item in data["checks"] if item["id"] == "api_status")
    api_status["details"]["api_auth_enabled"] = False
    remote_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    report = readiness.build_readiness_report(remote_smoke=remote_report)

    remote_section = section_by_id(report, "remote_platform_smoke")
    details = check_by_id(remote_section, "remote_smoke_valid")["details"]
    assert report["overall_status"] == "failed"
    assert remote_section["status"] == "fail"
    assert "remote smoke api_status must prove API token auth is enabled" in details["errors"]


def test_platform_readiness_rejects_remote_smoke_without_signed_identity(tmp_path):
    readiness = load_readiness_module()
    remote_report = remote_smoke_report(tmp_path)
    data = json.loads(remote_report.read_text(encoding="utf-8"))
    api_status = next(item for item in data["checks"] if item["id"] == "api_status")
    api_status["details"]["signed_identity_context_enabled"] = False
    remote_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    report = readiness.build_readiness_report(remote_smoke=remote_report)

    remote_section = section_by_id(report, "remote_platform_smoke")
    details = check_by_id(remote_section, "remote_smoke_valid")["details"]
    assert report["overall_status"] == "failed"
    assert remote_section["status"] == "fail"
    assert "remote smoke api_status must prove signed identity context is enabled" in details["errors"]


def test_platform_readiness_rejects_remote_smoke_with_historical_outputs(tmp_path):
    readiness = load_readiness_module()
    remote_report = remote_smoke_report(tmp_path)
    data = json.loads(remote_report.read_text(encoding="utf-8"))
    api_status = next(item for item in data["checks"] if item["id"] == "api_status")
    api_status["details"]["historical_outputs_exposed"] = True
    remote_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    report = readiness.build_readiness_report(remote_smoke=remote_report)

    remote_section = section_by_id(report, "remote_platform_smoke")
    details = check_by_id(remote_section, "remote_smoke_valid")["details"]
    assert report["overall_status"] == "failed"
    assert remote_section["status"] == "fail"
    assert "remote smoke api_status must prove historical outputs are hidden" in details["errors"]


def test_platform_readiness_rejects_remote_smoke_with_invalid_output_ttl(tmp_path):
    readiness = load_readiness_module()
    remote_report = remote_smoke_report(tmp_path)
    data = json.loads(remote_report.read_text(encoding="utf-8"))
    api_status = next(item for item in data["checks"] if item["id"] == "api_status")
    api_status["details"]["output_ttl_hours"] = 999
    remote_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    report = readiness.build_readiness_report(remote_smoke=remote_report)

    remote_section = section_by_id(report, "remote_platform_smoke")
    details = check_by_id(remote_section, "remote_smoke_valid")["details"]
    assert report["overall_status"] == "failed"
    assert remote_section["status"] == "fail"
    assert "remote smoke api_status must prove output TTL is 1..168 hours" in details["errors"]


def test_platform_readiness_rejects_remote_smoke_with_invalid_audit_retention(tmp_path):
    readiness = load_readiness_module()
    remote_report = remote_smoke_report(tmp_path)
    data = json.loads(remote_report.read_text(encoding="utf-8"))
    api_status = next(item for item in data["checks"] if item["id"] == "api_status")
    api_status["details"]["audit_retention_days"] = 0
    remote_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    report = readiness.build_readiness_report(remote_smoke=remote_report)

    remote_section = section_by_id(report, "remote_platform_smoke")
    details = check_by_id(remote_section, "remote_smoke_valid")["details"]
    assert report["overall_status"] == "failed"
    assert remote_section["status"] == "fail"
    assert "remote smoke api_status must prove audit retention is 1..365 days" in details["errors"]


def test_platform_readiness_rejects_remote_smoke_with_unprotected_plugin(tmp_path):
    readiness = load_readiness_module()
    remote_report = remote_smoke_report(tmp_path)
    data = json.loads(remote_report.read_text(encoding="utf-8"))
    protected = next(item for item in data["checks"] if item["id"] == "protected_endpoints_require_token")
    protected["details"]["status_codes"]["consult_ask"] = 200
    remote_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    report = readiness.build_readiness_report(remote_smoke=remote_report)

    remote_section = section_by_id(report, "remote_platform_smoke")
    details = check_by_id(remote_section, "remote_smoke_valid")["details"]
    assert report["overall_status"] == "failed"
    assert remote_section["status"] == "fail"
    assert "remote smoke protected endpoints must reject missing token: consult_ask" in details["errors"]


def test_platform_readiness_rejects_remote_smoke_with_unprotected_operational_surface(tmp_path):
    readiness = load_readiness_module()
    remote_report = remote_smoke_report(tmp_path)
    data = json.loads(remote_report.read_text(encoding="utf-8"))
    operational = next(item for item in data["checks"] if item["id"] == "operational_surfaces_require_token")
    operational["details"]["status_codes"]["openapi_json"] = 200
    remote_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    report = readiness.build_readiness_report(remote_smoke=remote_report)

    remote_section = section_by_id(report, "remote_platform_smoke")
    details = check_by_id(remote_section, "remote_smoke_valid")["details"]
    assert report["overall_status"] == "failed"
    assert remote_section["status"] == "fail"
    assert "remote smoke operational surfaces must reject missing token: openapi_json" in details["errors"]


def test_platform_readiness_rejects_remote_smoke_with_unprotected_download_endpoint(tmp_path):
    readiness = load_readiness_module()
    remote_report = remote_smoke_report(tmp_path)
    data = json.loads(remote_report.read_text(encoding="utf-8"))
    download = next(item for item in data["checks"] if item["id"] == "download_endpoint_requires_token")
    download["details"]["status_code"] = 200
    remote_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    report = readiness.build_readiness_report(remote_smoke=remote_report)

    remote_section = section_by_id(report, "remote_platform_smoke")
    details = check_by_id(remote_section, "remote_smoke_valid")["details"]
    assert report["overall_status"] == "failed"
    assert remote_section["status"] == "fail"
    assert "remote smoke download endpoint must reject missing token" in details["errors"]


def test_platform_readiness_rejects_remote_smoke_with_invalid_token_download(tmp_path):
    readiness = load_readiness_module()
    remote_report = remote_smoke_report(tmp_path)
    data = json.loads(remote_report.read_text(encoding="utf-8"))
    download = next(item for item in data["checks"] if item["id"] == "download_endpoint_allows_token")
    download["details"]["byte_count"] = 0
    download["details"]["xlsx_zip_header"] = False
    remote_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    report = readiness.build_readiness_report(remote_smoke=remote_report)

    remote_section = section_by_id(report, "remote_platform_smoke")
    details = check_by_id(remote_section, "remote_smoke_valid")["details"]
    assert report["overall_status"] == "failed"
    assert remote_section["status"] == "fail"
    assert "remote smoke download access must prove a non-empty generated file" in details["errors"]
    assert "remote smoke download access must return a valid xlsx zip payload" in details["errors"]


def test_platform_readiness_rejects_remote_smoke_with_mismatched_download_paths(tmp_path):
    readiness = load_readiness_module()
    remote_report = remote_smoke_report(tmp_path)
    data = json.loads(remote_report.read_text(encoding="utf-8"))
    download = next(item for item in data["checks"] if item["id"] == "download_endpoint_allows_token")
    download["details"]["download_path"] = "/download/other.xlsx"
    remote_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    report = readiness.build_readiness_report(remote_smoke=remote_report)

    remote_section = section_by_id(report, "remote_platform_smoke")
    details = check_by_id(remote_section, "remote_smoke_valid")["details"]
    assert report["overall_status"] == "failed"
    assert remote_section["status"] == "fail"
    assert "remote smoke download checks must use the same generated file path" in details["errors"]


def test_platform_readiness_rejects_remote_smoke_with_unprotected_audit_summary(tmp_path):
    readiness = load_readiness_module()
    remote_report = remote_smoke_report(tmp_path)
    data = json.loads(remote_report.read_text(encoding="utf-8"))
    audit = next(item for item in data["checks"] if item["id"] == "audit_summary_requires_auditor")
    audit["details"]["non_auditor_status_code"] = 200
    remote_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    report = readiness.build_readiness_report(remote_smoke=remote_report)

    remote_section = section_by_id(report, "remote_platform_smoke")
    details = check_by_id(remote_section, "remote_smoke_valid")["details"]
    assert report["overall_status"] == "failed"
    assert remote_section["status"] == "fail"
    assert "remote smoke audit summary must reject non-auditor access" in details["errors"]


def test_platform_readiness_rejects_remote_smoke_with_unprotected_audit_events(tmp_path):
    readiness = load_readiness_module()
    remote_report = remote_smoke_report(tmp_path)
    data = json.loads(remote_report.read_text(encoding="utf-8"))
    audit = next(item for item in data["checks"] if item["id"] == "audit_events_requires_auditor")
    audit["details"]["non_auditor_status_code"] = 200
    remote_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    report = readiness.build_readiness_report(remote_smoke=remote_report)

    remote_section = section_by_id(report, "remote_platform_smoke")
    details = check_by_id(remote_section, "remote_smoke_valid")["details"]
    assert report["overall_status"] == "failed"
    assert remote_section["status"] == "fail"
    assert "remote smoke audit events must reject non-auditor access" in details["errors"]


def test_platform_readiness_rejects_remote_smoke_with_raw_detail_export(tmp_path):
    readiness = load_readiness_module()
    remote_report = remote_smoke_report(tmp_path)
    data = json.loads(remote_report.read_text(encoding="utf-8"))
    api_status = next(item for item in data["checks"] if item["id"] == "api_status")
    api_status["details"]["raw_detail_export_enabled"] = True
    remote_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    report = readiness.build_readiness_report(remote_smoke=remote_report)

    remote_section = section_by_id(report, "remote_platform_smoke")
    details = check_by_id(remote_section, "remote_smoke_valid")["details"]
    assert report["overall_status"] == "failed"
    assert remote_section["status"] == "fail"
    assert "remote smoke api_status must prove raw detail export is disabled" in details["errors"]


def test_platform_readiness_rejects_remote_smoke_with_unredacted_sensitive_consult(tmp_path):
    readiness = load_readiness_module()
    remote_report = remote_smoke_report(tmp_path)
    data = json.loads(remote_report.read_text(encoding="utf-8"))
    consult = next(item for item in data["checks"] if item["id"] == "consult_sensitive_redaction")
    consult["details"]["sensitive_finding_count"] = 1
    consult["details"]["sensitive_finding_types"] = ["phone"]
    remote_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    report = readiness.build_readiness_report(remote_smoke=remote_report)

    remote_section = section_by_id(report, "remote_platform_smoke")
    details = check_by_id(remote_section, "remote_smoke_valid")["details"]
    assert report["overall_status"] == "failed"
    assert remote_section["status"] == "fail"
    assert "remote smoke consult sensitive redaction must not return sensitive values" in details["errors"]


def test_platform_readiness_rejects_remote_smoke_with_unredacted_sensitive_notice(tmp_path):
    readiness = load_readiness_module()
    remote_report = remote_smoke_report(tmp_path)
    data = json.loads(remote_report.read_text(encoding="utf-8"))
    notice = next(item for item in data["checks"] if item["id"] == "notice_sensitive_redaction")
    notice["details"]["sensitive_finding_count"] = 1
    notice["details"]["sensitive_finding_types"] = ["phone"]
    remote_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    report = readiness.build_readiness_report(remote_smoke=remote_report)

    remote_section = section_by_id(report, "remote_platform_smoke")
    details = check_by_id(remote_section, "remote_smoke_valid")["details"]
    assert report["overall_status"] == "failed"
    assert remote_section["status"] == "fail"
    assert "remote smoke notice sensitive redaction must not return sensitive values" in details["errors"]


def test_platform_readiness_rejects_remote_smoke_missing_required_checks(tmp_path):
    readiness = load_readiness_module()
    evidence = complete_evidence(tmp_path)
    remote_report = remote_smoke_report(tmp_path)
    data = json.loads(remote_report.read_text(encoding="utf-8"))
    data["checks"] = [item for item in data["checks"] if item["id"] != "frontend_assets"]
    remote_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    report = readiness.build_readiness_report(evidence=evidence, remote_smoke=remote_report)

    remote_section = section_by_id(report, "remote_platform_smoke")
    details = check_by_id(remote_section, "remote_smoke_valid")["details"]
    assert report["overall_status"] == "failed"
    assert remote_section["status"] == "fail"
    assert details["missing_required_ids"] == ["frontend_assets"]


def test_platform_readiness_rejects_remote_smoke_sensitive_content(tmp_path):
    readiness = load_readiness_module()
    remote_report = remote_smoke_report(tmp_path)
    token_value = "realproductiontoken123456"
    data = json.loads(remote_report.read_text(encoding="utf-8"))
    data["checks"][0]["details"] = {
        "request_header": "Authorization: " + "Bearer " + token_value
    }
    remote_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    report = readiness.build_readiness_report(remote_smoke=remote_report)

    remote_section = section_by_id(report, "remote_platform_smoke")
    details = check_by_id(remote_section, "remote_smoke_valid")["details"]
    rendered = json.dumps(report, ensure_ascii=False)
    assert report["overall_status"] == "failed"
    assert remote_section["status"] == "fail"
    assert details["sensitive_finding_count"] == 1
    assert "remote smoke report contains sensitive-looking values" in details["errors"]
    assert token_value not in rendered


def test_platform_readiness_rejects_remote_smoke_without_timezone_generated_at(tmp_path):
    readiness = load_readiness_module()
    remote_report = remote_smoke_report(tmp_path)
    data = json.loads(remote_report.read_text(encoding="utf-8"))
    data["generated_at"] = "2026-06-20T20:00:00"
    remote_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    report = readiness.build_readiness_report(remote_smoke=remote_report)

    remote_section = section_by_id(report, "remote_platform_smoke")
    details = check_by_id(remote_section, "remote_smoke_valid")["details"]
    assert report["overall_status"] == "failed"
    assert remote_section["status"] == "fail"
    assert "remote smoke report generated_at must include timezone" in details["errors"]


def test_platform_readiness_rejects_remote_smoke_future_generated_at(tmp_path):
    readiness = load_readiness_module()
    remote_report = remote_smoke_report(tmp_path)
    data = json.loads(remote_report.read_text(encoding="utf-8"))
    data["generated_at"] = "2999-01-01T00:00:00+00:00"
    remote_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    report = readiness.build_readiness_report(remote_smoke=remote_report)

    remote_section = section_by_id(report, "remote_platform_smoke")
    details = check_by_id(remote_section, "remote_smoke_valid")["details"]
    assert report["overall_status"] == "failed"
    assert remote_section["status"] == "fail"
    assert "remote smoke report generated_at must not be in the future" in details["errors"]


def test_platform_readiness_cli_writes_json_report(tmp_path):
    report_path = tmp_path / "readiness.json"
    action_plan_path = tmp_path / "readiness_action_plan.md"

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_PATH),
            "--output",
            str(report_path),
            "--action-plan-output",
            str(action_plan_path),
        ],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Platform readiness" in result.stdout
    assert "Platform readiness action plan written" in result.stdout
    assert "Action plan:" in result.stdout
    report = json.loads(report_path.read_text(encoding="utf-8"))
    action_plan = action_plan_path.read_text(encoding="utf-8")
    assert report["schema_version"] == "zhifutong.platform_readiness.v1"
    assert report["overall_status"] == "repo_ready_platform_pending"
    assert report["next_actions"][0]["id"] == "deploy_backend_https"
    assert "# 智服通平台上线行动清单" in action_plan
    assert "deploy_backend_https" in action_plan
    assert "run_remote_smoke" in action_plan
    assert "final_product_gate.py" in action_plan
    assert "api_token=" not in action_plan.lower()
