import importlib.util
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

from image_fixtures import png_screenshot


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "build_release_package.py"
MANIFEST_PATH = REPO_ROOT / "docs" / "release_manifest.json"
REMOTE_BASE_URL = "https://zhifutong-demo.dlut.edu.cn"
REQUIRED_CONFIGURATION_IDS = [
    "agent_home",
    "consult_plugin",
    "employment_plugin",
    "knowledge_base",
    "notice_plugin",
    "question_logs_statistics",
    "recommended_questions",
    "team_permissions",
    "workflow_overview",
]
REQUIRED_ACCEPTANCE_CASE_IDS = [
    "product_scope_and_platform_entry",
    "knowledge_base_quality_review",
    "employment_analysis_happy_path",
    "employment_quality_review",
    "notice_generation_review",
    "consult_hit_with_citations",
    "consult_miss_handoff",
    "sensitive_input_redaction",
    "team_permission_boundary",
    "question_logs_statistics_review",
    "remote_plugin_chain_and_final_gate",
]
FAKE_SCREENSHOT = png_screenshot()


def load_release_module():
    spec = importlib.util.spec_from_file_location("build_release_package", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_release_manifest_selects_safe_product_files_only():
    release = load_release_module()
    manifest = release.load_manifest(MANIFEST_PATH)
    files = release.select_release_files(release.git_tracked_files(), manifest)

    assert ".github/dependabot.yml" in files
    assert ".github/workflows/python-ci.yml" in files
    assert "docs/platform/openapi.json" in files
    assert "docs/platform/plugin_manifest.json" in files
    assert "docs/platform/training_alignment.json" in files
    assert "docs/API_CONTRACT.md" in files
    assert "docs/ERROR_CODES.md" in files
    assert "docs/PLATFORM_TRAINING_ALIGNMENT.md" in files
    assert "docs/PLATFORM_REMOTE_SMOKE.md" in files
    assert "excel_dify_project/frontend/dist/index.html" in files
    assert "excel_dify_project/sample_data/employment_sample_anonymized.xlsx" in files
    assert "excel_dify_project/scripts/export_platform_setup_bundle.py" in files
    assert "excel_dify_project/scripts/prepare_platform_operator_pack.py" in files
    assert "excel_dify_project/scripts/validate_platform_operator_pack.py" in files
    assert "excel_dify_project/scripts/audit_deployment_config.py" in files
    assert "excel_dify_project/scripts/final_product_gate.py" in files
    assert "excel_dify_project/scripts/init_platform_evidence.py" in files
    assert "excel_dify_project/scripts/platform_evidence_report.py" in files
    assert "excel_dify_project/scripts/preflight_release.py" in files
    assert "excel_dify_project/scripts/record_remote_smoke_evidence.py" in files
    assert "excel_dify_project/scripts/remote_platform_smoke.py" in files
    assert "excel_dify_project/scripts/sync_policies.py" in files
    assert "excel_dify_project/scripts/validate_platform_contract.py" in files
    assert "excel_dify_project/scripts/validate_dify_workflow_blueprint.py" in files
    assert "excel_dify_project/scripts/validate_env_template.py" in files
    assert "excel_dify_project/scripts/validate_frontend_dist.py" in files
    assert "excel_dify_project/scripts/verify_release_package.py" in files
    assert "excel_dify_project/scripts/verify_final_artifacts.py" in files
    assert "excel_dify_project/scripts/validate_training_alignment.py" in files
    assert "excel_dify_project/zhifutong/app.py" in files

    joined = "\n".join(files)
    assert "excel_dify_project/咨询/" not in joined
    assert "excel_dify_project/简报/" not in joined
    assert "excel_dify_project/policies/" not in joined
    assert "excel_dify_project/0615.txt" not in files
    assert "excel_dify_project/.env" not in files
    assert "docs/OVERNIGHT_WORKLOG.md" not in files
    assert "docs/UPGRADE_PLAN.md" not in files
    assert "excel_dify_project/outputs/" not in joined
    assert "excel_dify_project/logs/" not in joined
    assert len(files) == len(set(files))


def test_release_manifest_records_manual_review_materials():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

    assert "excel_dify_project/咨询/" in manifest["manual_review_materials"]
    assert "excel_dify_project/简报/" in manifest["manual_review_materials"]
    assert "excel_dify_project/policies/" in manifest["manual_review_materials"]
    assert "excel_dify_project/0615.txt" in manifest["manual_review_materials"]


def test_release_package_dry_run_lists_selected_files():
    result = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--allow-dirty", "--dry-run"],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Release package dry run" in result.stdout
    assert "docs/platform/openapi.json" in result.stdout
    assert "excel_dify_project/咨询/" not in result.stdout


def test_release_package_zip_contains_metadata(tmp_path):
    release = load_release_module()
    manifest = release.load_manifest(MANIFEST_PATH)
    files = release.select_release_files(release.git_tracked_files(), manifest)
    output_path = tmp_path / "release.zip"

    release.build_release_zip(manifest, files, output_path)

    assert output_path.is_file()
    with zipfile.ZipFile(output_path) as archive:
        names = set(archive.namelist())
        root = f"{manifest['package_name']}/"
        metadata_name = root + "RELEASE_CONTENTS.json"

        assert root + "docs/platform/openapi.json" in names
        assert root + ".github/dependabot.yml" in names
        assert root + ".github/workflows/python-ci.yml" in names
        assert root + "docs/platform/training_alignment.json" in names
        assert root + "docs/API_CONTRACT.md" in names
        assert root + "docs/ERROR_CODES.md" in names
        assert root + "docs/PLATFORM_TRAINING_ALIGNMENT.md" in names
        assert root + "docs/PLATFORM_REMOTE_SMOKE.md" in names
        assert root + "excel_dify_project/scripts/export_platform_setup_bundle.py" in names
        assert root + "excel_dify_project/scripts/prepare_platform_operator_pack.py" in names
        assert root + "excel_dify_project/scripts/validate_platform_operator_pack.py" in names
        assert root + "excel_dify_project/scripts/audit_deployment_config.py" in names
        assert root + "excel_dify_project/scripts/final_product_gate.py" in names
        assert root + "excel_dify_project/scripts/init_platform_evidence.py" in names
        assert root + "excel_dify_project/scripts/platform_evidence_report.py" in names
        assert root + "excel_dify_project/scripts/record_remote_smoke_evidence.py" in names
        assert root + "excel_dify_project/scripts/remote_platform_smoke.py" in names
        assert root + "excel_dify_project/scripts/sync_policies.py" in names
        assert root + "excel_dify_project/scripts/validate_platform_contract.py" in names
        assert root + "excel_dify_project/scripts/validate_dify_workflow_blueprint.py" in names
        assert root + "excel_dify_project/scripts/validate_env_template.py" in names
        assert root + "excel_dify_project/scripts/validate_frontend_dist.py" in names
        assert root + "excel_dify_project/scripts/verify_release_package.py" in names
        assert root + "excel_dify_project/scripts/verify_final_artifacts.py" in names
        assert root + "excel_dify_project/scripts/validate_training_alignment.py" in names
        assert root + "excel_dify_project/zhifutong/app.py" in names
        assert metadata_name in names
        assert not any("/咨询/" in name or "/简报/" in name or "/policies/" in name for name in names)
        assert root + "docs/OVERNIGHT_WORKLOG.md" not in names
        assert root + "docs/UPGRADE_PLAN.md" not in names

        metadata = json.loads(archive.read(metadata_name).decode("utf-8"))
        assert metadata["schema_version"] == "zhifutong.release_contents.v1"
        assert metadata["package_name"] == manifest["package_name"]
        assert metadata["git_commit"] == release.git_short_sha()
        assert metadata["file_count"] == len(files)
        assert metadata["manual_review_materials_excluded"] == manifest["manual_review_materials"]
        assert metadata["platform_evidence_included"] is False
        assert metadata["remote_smoke_included"] is False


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
    report_path = tmp_path / "remote_smoke.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report_path


def test_release_package_can_attach_validated_platform_evidence(tmp_path):
    release = load_release_module()
    manifest = release.load_manifest(MANIFEST_PATH)
    files = release.select_release_files(release.git_tracked_files(), manifest)
    evidence_dir = tmp_path / "platform_evidence"
    screenshot_dir = evidence_dir / "screenshots"
    reports_dir = evidence_dir / "reports"
    screenshot_dir.mkdir(parents=True)
    reports_dir.mkdir(parents=True)
    evidence_path = evidence_dir / "evidence.json"
    screenshot_path = screenshot_dir / "01_agent_home.png"
    screenshot_path.write_bytes(FAKE_SCREENSHOT)
    archived_remote_report = remote_smoke_report(reports_dir)
    archived_remote_payload = json.loads(archived_remote_report.read_text(encoding="utf-8"))
    archived_remote_sha256 = hashlib.sha256(archived_remote_report.read_bytes()).hexdigest()
    evidence_path.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "agent": {
                    "name": "智服通学生服务中心智能体",
                    "platform_url": "https://chat.dlut.edu.cn/",
                    "backend_base_url": REMOTE_BASE_URL,
                    "platform_app_id": "app-demo",
                    "configured_by": "team",
                    "configured_at": "2026-06-20T20:00:00+08:00",
                    "repo_commit": release.git_short_sha(),
                },
                "configuration_evidence": [
                    {
                        "id": item_id,
                        "status": "passed",
                        "evidence_files": ["screenshots/01_agent_home.png"],
                    }
                    for item_id in REQUIRED_CONFIGURATION_IDS
                ],
                "acceptance_cases": [
                    {
                        "id": item_id,
                        "status": "passed",
                        "evidence_files": (
                            ["reports/remote_smoke.json"]
                            if item_id == "remote_plugin_chain_and_final_gate"
                            else ["screenshots/01_agent_home.png"]
                        ),
                        "notes": (
                            "远程冒烟已归档；"
                            f"overall_status={archived_remote_payload['overall_status']}; "
                            f"generated_at={archived_remote_payload['generated_at']}; "
                            f"check_count={len(archived_remote_payload['checks'])}; "
                            f"base_url={archived_remote_payload['base_url']}; "
                            f"sha256={archived_remote_sha256}"
                        )
                        if item_id == "remote_plugin_chain_and_final_gate"
                        else "已使用脱敏样例完成。",
                    }
                    for item_id in REQUIRED_ACCEPTANCE_CASE_IDS
                ],
                "security_confirmations": {
                    "team_only_permissions": True,
                    "api_token_stored_as_secret": True,
                    "screenshots_redacted": True,
                    "sample_data_only": True,
                    "no_sensitive_logs": True,
                    "knowledge_base_desensitized": True,
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    release.run_evidence_validation(evidence_path)
    evidence_files = release.collect_platform_evidence_files(evidence_path)
    remote_smoke_file = release.validate_remote_smoke_report(archived_remote_report)
    output_path = tmp_path / "release-with-evidence.zip"

    release.build_release_zip(manifest, files, output_path, evidence_files, remote_smoke_file)

    with zipfile.ZipFile(output_path) as archive:
        names = set(archive.namelist())
        root = f"{manifest['package_name']}/"
        assert root + "platform_evidence/evidence.json" in names
        assert root + "platform_evidence/remote_smoke.json" in names
        assert root + "platform_evidence/reports/remote_smoke.json" in names
        assert root + "platform_evidence/screenshots/01_agent_home.png" in names

        metadata = json.loads(archive.read(root + "RELEASE_CONTENTS.json").decode("utf-8"))
        assert metadata["platform_evidence_included"] is True
        assert metadata["remote_smoke_included"] is True
        assert metadata["remote_smoke_file"] == "remote_smoke.json"
        assert metadata["remote_smoke_sha256"]
        assert metadata["platform_evidence_files"] == [
            "evidence.json",
            "reports/remote_smoke.json",
            "screenshots/01_agent_home.png",
        ]
        assert [item["path"] for item in metadata["platform_evidence_file_hashes"]] == [
            "evidence.json",
            "reports/remote_smoke.json",
            "screenshots/01_agent_home.png",
        ]
        assert all(item["sha256"] for item in metadata["platform_evidence_file_hashes"])


def test_release_package_requires_remote_smoke_when_evidence_references_archived_report(tmp_path):
    release = load_release_module()
    archived_report = remote_smoke_report(tmp_path)
    evidence_files = [
        (tmp_path / "evidence.json", "evidence.json"),
        (archived_report, "reports/remote_smoke.json"),
    ]
    (tmp_path / "evidence.json").write_text("{}", encoding="utf-8")

    try:
        release.validate_remote_smoke_attachment(evidence_files, None)
    except RuntimeError as exc:
        assert "pass the same report via --remote-smoke" in str(exc)
    else:
        raise AssertionError("archived remote smoke evidence must require --remote-smoke")


def test_release_package_rejects_mismatched_archived_remote_smoke(tmp_path):
    release = load_release_module()
    archived_dir = tmp_path / "archived"
    supplied_dir = tmp_path / "supplied"
    archived_dir.mkdir()
    supplied_dir.mkdir()
    archived_report = remote_smoke_report(archived_dir)
    supplied_report = remote_smoke_report(supplied_dir)
    data = json.loads(supplied_report.read_text(encoding="utf-8"))
    data["base_url"] = "https://different-demo.dlut.edu.cn"
    supplied_report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    evidence_files = [
        (tmp_path / "evidence.json", "evidence.json"),
        (archived_report, "reports/remote_smoke.json"),
    ]
    remote_smoke_file = release.validate_remote_smoke_report(supplied_report)

    try:
        release.validate_remote_smoke_attachment(evidence_files, remote_smoke_file)
    except RuntimeError as exc:
        assert "must match platform evidence reports/remote_smoke.json" in str(exc)
    else:
        raise AssertionError("mismatched archived and supplied remote smoke reports must not be packaged")


def test_release_package_rejects_failed_remote_smoke(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path, overall_status="failed")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "must be ready" in str(exc)
    else:
        raise AssertionError("failed remote smoke reports must not be packaged")


def test_release_package_rejects_remote_smoke_warnings(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path, overall_status="ready_with_warnings")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "must be ready" in str(exc)
    else:
        raise AssertionError("warning remote smoke reports must not be packaged")


def test_release_package_rejects_ready_remote_smoke_with_http_base_url(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    data["base_url"] = "http://zhifutong-demo.dlut.edu.cn"
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "base_url must use HTTPS" in str(exc)
    else:
        raise AssertionError("ready remote smoke reports must use HTTPS before packaging")


def test_release_package_rejects_placeholder_remote_smoke_base_url(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    data["base_url"] = "https://your-demo-domain.example"
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "real backend URL, not a placeholder" in str(exc)
    else:
        raise AssertionError("remote smoke reports must not package placeholder base_url values")


def test_release_package_rejects_localhost_remote_smoke_base_url(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    data["base_url"] = "https://127.0.0.1:8010"
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "must not point to localhost or loopback addresses" in str(exc)
    else:
        raise AssertionError("remote smoke reports must not package localhost base_url values")


def test_release_package_rejects_non_ascii_remote_smoke_base_url(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    data["base_url"] = "https://\u771f\u5b9e\u540e\u7aef\u57df\u540d"
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "real backend URL, not a placeholder" in str(exc)
    else:
        raise AssertionError("remote smoke reports must reject non-ASCII placeholder hosts")


def test_release_package_rejects_remote_smoke_base_url_credentials(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    data["base_url"] = "https://user:secret@zhifutong-demo.dlut.edu.cn"
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "must not contain credentials" in str(exc)
    else:
        raise AssertionError("remote smoke reports must not embed credentials in base_url")


def test_release_package_rejects_remote_smoke_without_api_auth(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    api_status = next(item for item in data["checks"] if item["id"] == "api_status")
    api_status["details"]["api_auth_enabled"] = False
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "API token auth is enabled" in str(exc)
    else:
        raise AssertionError("final remote smoke reports must prove API token auth is enabled")


def test_release_package_rejects_remote_smoke_without_signed_identity(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    api_status = next(item for item in data["checks"] if item["id"] == "api_status")
    api_status["details"]["signed_identity_context_enabled"] = False
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "signed identity context is enabled" in str(exc)
    else:
        raise AssertionError("final remote smoke reports must prove signed identity context is enabled")


def test_release_package_rejects_remote_smoke_with_historical_outputs(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    api_status = next(item for item in data["checks"] if item["id"] == "api_status")
    api_status["details"]["historical_outputs_exposed"] = True
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "historical outputs are hidden" in str(exc)
    else:
        raise AssertionError("final remote smoke reports must prove historical outputs are hidden")


def test_release_package_rejects_remote_smoke_with_invalid_output_ttl(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    api_status = next(item for item in data["checks"] if item["id"] == "api_status")
    api_status["details"]["output_ttl_hours"] = 999
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "output TTL is 1..168 hours" in str(exc)
    else:
        raise AssertionError("final remote smoke reports must prove bounded output TTL")


def test_release_package_rejects_remote_smoke_with_invalid_audit_retention(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    api_status = next(item for item in data["checks"] if item["id"] == "api_status")
    api_status["details"]["audit_retention_days"] = 0
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "audit retention is 1..365 days" in str(exc)
    else:
        raise AssertionError("final remote smoke reports must prove bounded audit retention")


def test_release_package_rejects_remote_smoke_with_unprotected_plugin(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    protected = next(item for item in data["checks"] if item["id"] == "protected_endpoints_require_token")
    protected["details"]["status_codes"]["notice_generate"] = 200
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "protected endpoints must reject missing token" in str(exc)
        assert "notice_generate" in str(exc)
    else:
        raise AssertionError("final remote smoke reports must prove protected plugins reject missing tokens")


def test_release_package_rejects_remote_smoke_with_unprotected_operational_surface(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    operational = next(item for item in data["checks"] if item["id"] == "operational_surfaces_require_token")
    operational["details"]["status_codes"]["docs"] = 200
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "operational surfaces must reject missing token" in str(exc)
        assert "docs" in str(exc)
    else:
        raise AssertionError("final remote smoke reports must prove operational surfaces reject missing tokens")


def test_release_package_rejects_remote_smoke_with_unprotected_download_endpoint(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    download = next(item for item in data["checks"] if item["id"] == "download_endpoint_requires_token")
    download["details"]["status_code"] = 200
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "download endpoint must reject missing token" in str(exc)
    else:
        raise AssertionError("final remote smoke reports must prove downloads reject missing tokens")


def test_release_package_rejects_remote_smoke_with_unsafe_download_path(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    for check_id in ("download_endpoint_requires_token", "download_endpoint_allows_token"):
        download = next(item for item in data["checks"] if item["id"] == check_id)
        download["details"]["download_path"] = "/download/safe.xlsx?api_token=secret"
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "must include a safe /download/ path" in str(exc)
    else:
        raise AssertionError("final remote smoke reports must reject credential-bearing download paths")


def test_release_package_rejects_remote_smoke_with_mismatched_download_paths(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    download = next(item for item in data["checks"] if item["id"] == "download_endpoint_allows_token")
    download["details"]["download_path"] = "/download/other.xlsx"
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "download checks must use the same generated file path" in str(exc)
    else:
        raise AssertionError("final remote smoke reports must use the same download path for both checks")


def test_release_package_rejects_remote_smoke_with_invalid_token_download(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    download = next(item for item in data["checks"] if item["id"] == "download_endpoint_allows_token")
    download["details"]["xlsx_zip_header"] = False
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "download access must return a valid xlsx zip payload" in str(exc)
    else:
        raise AssertionError("final remote smoke reports must prove token downloads return valid xlsx")


def test_release_package_rejects_remote_smoke_with_unprotected_audit_summary(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    audit = next(item for item in data["checks"] if item["id"] == "audit_summary_requires_auditor")
    audit["details"]["non_auditor_status_code"] = 200
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "audit summary must reject non-auditor access" in str(exc)
    else:
        raise AssertionError("final remote smoke reports must prove audit summary rejects non-auditors")


def test_release_package_rejects_remote_smoke_with_unprotected_audit_events(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    audit = next(item for item in data["checks"] if item["id"] == "audit_events_requires_auditor")
    audit["details"]["non_auditor_status_code"] = 200
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "audit events must reject non-auditor access" in str(exc)
    else:
        raise AssertionError("final remote smoke reports must prove audit events reject non-auditors")


def test_release_package_rejects_remote_smoke_with_sensitive_audit_events(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    audit = next(item for item in data["checks"] if item["id"] == "audit_events_requires_auditor")
    audit["details"]["sensitive_finding_count"] = 1
    audit["details"]["sensitive_finding_types"] = ["phone"]
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "audit events must prove no sensitive values are returned" in str(exc)
    else:
        raise AssertionError("final remote smoke reports must prove audit events contain no sensitive values")


def test_release_package_rejects_remote_smoke_with_unredacted_sensitive_consult(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    consult = next(item for item in data["checks"] if item["id"] == "consult_sensitive_redaction")
    consult["details"]["sensitive_finding_count"] = 1
    consult["details"]["sensitive_finding_types"] = ["phone"]
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "consult sensitive redaction must not return sensitive values" in str(exc)
    else:
        raise AssertionError("final remote smoke reports must prove sensitive consult responses are redacted")


def test_release_package_rejects_remote_smoke_with_unredacted_sensitive_notice(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    notice = next(item for item in data["checks"] if item["id"] == "notice_sensitive_redaction")
    notice["details"]["sensitive_finding_count"] = 1
    notice["details"]["sensitive_finding_types"] = ["phone"]
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "notice sensitive redaction must not return sensitive values" in str(exc)
    else:
        raise AssertionError("final remote smoke reports must prove sensitive notice responses are redacted")


def test_release_package_rejects_remote_smoke_with_raw_detail_export(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    api_status = next(item for item in data["checks"] if item["id"] == "api_status")
    api_status["details"]["raw_detail_export_enabled"] = True
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "raw detail export is disabled" in str(exc)
    else:
        raise AssertionError("final remote smoke reports must prove raw detail export is disabled")


def test_release_package_rejects_remote_smoke_missing_frontend_checks(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    data["checks"] = [item for item in data["checks"] if item["id"] not in {"frontend_app", "frontend_assets"}]
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        message = str(exc)
        assert "missing required checks" in message
        assert "frontend_app" in message
        assert "frontend_assets" in message
    else:
        raise AssertionError("remote smoke reports without frontend checks must not be packaged")


def test_release_package_rejects_remote_smoke_secret_material(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    data["checks"][0]["details"] = {"llm_key": "sk-" + "A" * 40}
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "token material" in str(exc)
    else:
        raise AssertionError("remote smoke reports with secret material must not be packaged")


def test_release_package_rejects_remote_smoke_without_generated_at(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    data.pop("generated_at")
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "generated_at must be an ISO timestamp with timezone" in str(exc)
    else:
        raise AssertionError("remote smoke reports must include generated_at")


def test_release_package_rejects_remote_smoke_future_generated_at(tmp_path):
    release = load_release_module()
    report = remote_smoke_report(tmp_path)
    data = json.loads(report.read_text(encoding="utf-8"))
    data["generated_at"] = "2999-01-01T00:00:00+00:00"
    report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        release.validate_remote_smoke_report(report)
    except RuntimeError as exc:
        assert "generated_at must not be in the future" in str(exc)
    else:
        raise AssertionError("remote smoke reports must not use future generated_at values")
