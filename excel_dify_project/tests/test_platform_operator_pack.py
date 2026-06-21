import importlib.util
import json
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "prepare_platform_operator_pack.py"
VALIDATOR_PATH = PROJECT_ROOT / "scripts" / "validate_platform_operator_pack.py"


def load_pack_module():
    spec = importlib.util.spec_from_file_location("prepare_platform_operator_pack", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def load_validator_module():
    spec = importlib.util.spec_from_file_location("validate_platform_operator_pack", VALIDATOR_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_prepare_platform_operator_pack_generates_core_files(tmp_path):
    pack = load_pack_module()
    output_dir = tmp_path / "operator_pack"

    result = pack.prepare_operator_pack(output_dir)

    assert result["overall_status"] == "operator_action_required"
    assert (output_dir / "README.md").is_file()
    assert (output_dir / "OPERATOR_PACK_MANIFEST.json").is_file()
    assert (output_dir / "generated" / "platform_setup_bundle.md").is_file()
    assert (output_dir / "generated" / "platform_evidence_gap_report.md").is_file()
    assert (output_dir / "generated" / "deployment_config_audit.json").is_file()
    assert (output_dir / "generated" / "deployment_profile_matrix.json").is_file()
    assert (output_dir / "generated" / "deployment_profile_matrix.md").is_file()
    assert (output_dir / "generated" / "operator_task_checklist.json").is_file()
    assert (output_dir / "generated" / "operator_task_checklist.md").is_file()
    assert (output_dir / "generated" / "readiness_action_plan.json").is_file()
    assert (output_dir / "generated" / "readiness_action_plan.md").is_file()
    assert (output_dir / "generated" / "platform_evidence_starter" / "evidence.json").is_file()
    assert (output_dir / "generated" / "platform_evidence_starter" / "screenshot_manifest.md").is_file()
    assert (output_dir / "docs" / "platform" / "app_config.json").is_file()
    assert (output_dir / "docs" / "platform" / "product_acceptance_matrix.json").is_file()
    assert (output_dir / "docs" / "dify" / "workflow_blueprint.json").is_file()
    assert (output_dir / "docs" / "ARCHITECTURE.md").is_file()
    assert (output_dir / "docs" / "COMPETITION_PACKAGE.md").is_file()
    assert (output_dir / "docs" / "HANDOVER.md").is_file()
    assert (output_dir / "docs" / "KNOWLEDGE_BASE_SETUP.md").is_file()
    assert (output_dir / "docs" / "PROJECT_BRIEF.md").is_file()
    assert (output_dir / "docs" / "SECURITY_AUDIT.md").is_file()
    assert (output_dir / "docs" / "API_CONTRACT.md").is_file()
    assert (output_dir / "docs" / "ERROR_CODES.md").is_file()
    assert (output_dir / "docs" / "release_manifest.json").is_file()
    assert (output_dir / "docs" / "policy_sources.template.json").is_file()
    assert (output_dir / "docs" / "policy_sources.json").is_file()
    assert (output_dir / "excel_dify_project" / "scripts" / "sync_policies.py").is_file()
    assert (output_dir / "docs" / "PRODUCT_ACCEPTANCE_MATRIX.md").is_file()
    assert (output_dir / "docs" / "platform" / "code_blocks" / "extract_employment_summary.php").is_file()

    manifest = json.loads((output_dir / "OPERATOR_PACK_MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["schema_version"] == "zhifutong.platform_operator_pack.v1"
    assert manifest["does_not_include_real_platform_screenshots"] is True
    assert manifest["evidence_gap_status"] == "pending"
    assert manifest["training_alignment_status"] == "pass"
    assert "generated/platform_setup_bundle.md" in manifest["generated_files"].values()
    assert "docs/API_CONTRACT.md" in manifest["copied_files"]
    assert "docs/ARCHITECTURE.md" in manifest["copied_files"]
    assert "docs/COMPETITION_PACKAGE.md" in manifest["copied_files"]
    assert "docs/ERROR_CODES.md" in manifest["copied_files"]
    assert "docs/release_manifest.json" in manifest["copied_files"]
    assert "docs/policy_sources.json" in manifest["copied_files"]
    assert "excel_dify_project/scripts/sync_policies.py" in manifest["copied_files"]
    assert manifest["generated_files"]["deployment_profile_matrix"] == "generated/deployment_profile_matrix.json"
    assert manifest["generated_files"]["deployment_profile_matrix_markdown"] == "generated/deployment_profile_matrix.md"
    assert manifest["generated_files"]["task_checklist"] == "generated/operator_task_checklist.json"
    assert manifest["generated_files"]["task_checklist_markdown"] == "generated/operator_task_checklist.md"
    assert manifest["generated_files"]["readiness_action_plan"] == "generated/readiness_action_plan.json"
    assert manifest["generated_files"]["readiness_action_plan_markdown"] == "generated/readiness_action_plan.md"
    assert manifest["generated_files"]["evidence_starter"] == "generated/platform_evidence_starter/evidence.json"
    assert (
        manifest["generated_files"]["evidence_screenshot_manifest"]
        == "generated/platform_evidence_starter/screenshot_manifest.md"
    )
    assert "OPERATOR_PACK_MANIFEST.json" in manifest["generated_files"].values()
    assert any(item["path"] == "README.md" and item["sha256"] for item in manifest["file_hashes"])
    assert any(item["path"] == "generated/deployment_profile_matrix.json" and item["sha256"] for item in manifest["file_hashes"])
    assert any(item["path"] == "generated/deployment_profile_matrix.md" and item["sha256"] for item in manifest["file_hashes"])
    assert any(item["path"] == "generated/operator_task_checklist.json" and item["sha256"] for item in manifest["file_hashes"])
    assert any(item["path"] == "generated/operator_task_checklist.md" and item["sha256"] for item in manifest["file_hashes"])
    assert any(item["path"] == "generated/readiness_action_plan.json" and item["sha256"] for item in manifest["file_hashes"])
    assert any(item["path"] == "generated/readiness_action_plan.md" and item["sha256"] for item in manifest["file_hashes"])
    assert any(item["path"] == "generated/platform_evidence_starter/evidence.json" and item["sha256"] for item in manifest["file_hashes"])
    assert any(
        item["path"] == "generated/platform_evidence_starter/screenshot_manifest.md" and item["sha256"]
        for item in manifest["file_hashes"]
    )

    checklist = json.loads((output_dir / "generated" / "operator_task_checklist.json").read_text(encoding="utf-8"))
    assert checklist["schema_version"] == "zhifutong.platform_operator_task_checklist.v1"
    assert checklist["does_not_include_real_platform_screenshots"] is True
    assert {task["id"] for task in checklist["tasks"]} == {
        "copy_platform_app_profile",
        "configure_knowledge_base",
        "configure_platform_plugins",
        "configure_workflow_and_code_blocks",
        "lock_permissions_and_secrets",
        "run_remote_smoke",
        "fill_platform_evidence",
        "run_final_product_gate",
    }
    workflow_task = next(task for task in checklist["tasks"] if task["id"] == "configure_workflow_and_code_blocks")
    assert "docs/dify/workflow_blueprint.json" in workflow_task["source_docs"]
    assert "workflow_overview" in workflow_task["evidence"]["configuration_ids"]
    security_task = next(task for task in checklist["tasks"] if task["id"] == "lock_permissions_and_secrets")
    assert "question_logs_statistics" in security_task["evidence"]["configuration_ids"]
    assert "question_logs_statistics_review" in security_task["evidence"]["acceptance_case_ids"]
    assert "统计分析" in security_task["next_action"]
    remote_task = next(task for task in checklist["tasks"] if task["id"] == "run_remote_smoke")
    assert "agent.backend_base_url" in remote_task["next_action"]
    assert "base_url" in remote_task["next_action"]
    assert "operational_surfaces_require_token" in remote_task["next_action"]
    assert "download_endpoint_requires_token" in remote_task["next_action"]
    assert "download_endpoint_allows_token" in remote_task["next_action"]
    assert "audit_events_requires_auditor" in remote_task["next_action"]
    assert "notice_sensitive_redaction" in remote_task["next_action"]
    assert "consult_sensitive_redaction" in remote_task["next_action"]
    assert "/download/{filename}" in remote_task["next_action"]
    assert "xlsx" in remote_task["next_action"]
    assert "/audit/events" in remote_task["next_action"]
    assert "通知" in remote_task["next_action"]
    assert "敏感" in remote_task["next_action"]
    for protected_path in ("/files", "/docs", "/redoc", "/openapi.json"):
        assert protected_path in remote_task["next_action"]
    final_gate_task = next(task for task in checklist["tasks"] if task["id"] == "run_final_product_gate")
    assert final_gate_task["status"] == "blocked"
    assert "platform_evidence/evidence.json" in final_gate_task["evidence"]["evidence_files"]
    assert "platform_evidence/reports/remote_smoke.json" in final_gate_task["evidence"]["evidence_files"]
    fill_evidence_task = next(task for task in checklist["tasks"] if task["id"] == "fill_platform_evidence")
    assert "agent.backend_base_url" in fill_evidence_task["next_action"]
    assert "reports/remote_smoke.json" in fill_evidence_task["next_action"]

    deployment_matrix = json.loads((output_dir / "generated" / "deployment_profile_matrix.json").read_text(encoding="utf-8"))
    assert deployment_matrix["schema_version"] == "zhifutong.deployment_profile_matrix.v1"
    assert deployment_matrix["selected_profile"] == "local"
    assert deployment_matrix["does_not_include_secret_values"] is True
    assert {profile["id"] for profile in deployment_matrix["profiles"]} == {"local", "public", "platform"}
    platform_profile = next(profile for profile in deployment_matrix["profiles"] if profile["id"] == "platform")
    assert "--profile platform" in platform_profile["recommended_command"]
    assert "identity_context_secret" in platform_profile["audit_focus"]

    deployment_matrix_md = (output_dir / "generated" / "deployment_profile_matrix.md").read_text(encoding="utf-8")
    assert "# 部署配置 Profile 矩阵" in deployment_matrix_md
    assert "https://chat.dlut.edu.cn/" in deployment_matrix_md
    assert "--profile public" in deployment_matrix_md

    starter = json.loads(
        (output_dir / "generated" / "platform_evidence_starter" / "evidence.json").read_text(encoding="utf-8")
    )
    assert starter["agent"]["repo_commit"] == manifest["git_commit"]
    assert starter["agent"]["backend_base_url"] == ""
    assert starter["configuration_evidence"][0]["status"] == "pending"
    assert set(starter["security_confirmations"].values()) == {False}
    screenshot_manifest = (
        output_dir / "generated" / "platform_evidence_starter" / "screenshot_manifest.md"
    ).read_text(encoding="utf-8")
    assert "screenshots/01_agent_home.png" in screenshot_manifest
    assert "agent.backend_base_url" in screenshot_manifest
    assert "reports/remote_smoke.json" in screenshot_manifest

    checklist_md = (output_dir / "generated" / "operator_task_checklist.md").read_text(encoding="utf-8")
    assert "# 智服通平台操作任务清单" in checklist_md
    assert "- [ ]" in checklist_md
    assert "configure_workflow_and_code_blocks" in checklist_md
    assert "run_final_product_gate" in checklist_md
    assert "状态：`受阻`" in checklist_md
    assert "agent.backend_base_url" in checklist_md
    assert "base_url" in checklist_md
    assert "operational_surfaces_require_token" in checklist_md
    assert "download_endpoint_requires_token" in checklist_md
    assert "download_endpoint_allows_token" in checklist_md
    assert "audit_events_requires_auditor" in checklist_md
    assert "notice_sensitive_redaction" in checklist_md
    assert "consult_sensitive_redaction" in checklist_md
    assert "/openapi.json" in checklist_md
    assert "/download/{filename}" in checklist_md
    assert "xlsx" in checklist_md
    assert "/audit/events" in checklist_md
    assert "通知" in checklist_md
    assert "敏感" in checklist_md

    action_plan = json.loads((output_dir / "generated" / "readiness_action_plan.json").read_text(encoding="utf-8"))
    assert action_plan["schema_version"] == "zhifutong.readiness_action_plan.v1"
    assert action_plan["readiness_overall_status"] == "repo_ready_platform_pending"
    assert action_plan["does_not_include_secret_values"] is True
    assert action_plan["remote_smoke"].endswith("platform_evidence/reports/remote_smoke.json")
    assert [action["id"] for action in action_plan["next_actions"]] == [
        "deploy_backend_https",
        "run_remote_smoke",
        "complete_platform_evidence",
        "archive_remote_smoke",
        "run_final_readiness_and_gate",
    ]
    final_action = next(action for action in action_plan["next_actions"] if action["id"] == "run_final_readiness_and_gate")
    assert final_action["status"] == "blocked"
    assert "archive_remote_smoke" in final_action["blocked_by"]
    assert "final_product_gate.py" in "\n".join(final_action["commands"])
    action_plan_md = (output_dir / "generated" / "readiness_action_plan.md").read_text(encoding="utf-8")
    assert "# 平台上线行动清单" in action_plan_md
    assert "deploy_backend_https" in action_plan_md
    assert "remote_platform_smoke.py" in action_plan_md
    assert "record_remote_smoke_evidence.py" in action_plan_md
    assert "final_product_gate.py" in action_plan_md
    assert "api_token=" not in action_plan_md.lower()

    readme = (output_dir / "README.md").read_text(encoding="utf-8")
    assert "智服通平台配置操作包" in readme
    assert "不包含真实平台截图" in readme
    assert "operator_task_checklist.md" in readme
    assert "operator_task_checklist.json" in readme
    assert "readiness_action_plan.md" in readme
    assert "readiness_action_plan.json" in readme
    assert "deployment_profile_matrix.md" in readme
    assert "platform_evidence_starter/evidence.json" in readme
    assert "agent.backend_base_url" in readme
    assert "base_url" in readme
    assert "remote_platform_smoke.py" in readme
    assert "docs/API_CONTRACT.md" in readme
    assert "docs/ARCHITECTURE.md" in readme
    assert "docs/ERROR_CODES.md" in readme
    assert "excel_dify_project/scripts/sync_policies.py" in readme

    serialized = "\n".join(
        path.read_text(encoding="utf-8")
        for path in [
            output_dir / "README.md",
            output_dir / "OPERATOR_PACK_MANIFEST.json",
            output_dir / "generated" / "deployment_config_audit.json",
            output_dir / "generated" / "deployment_profile_matrix.json",
            output_dir / "generated" / "deployment_profile_matrix.md",
            output_dir / "generated" / "readiness_action_plan.json",
            output_dir / "generated" / "readiness_action_plan.md",
        ]
    )
    assert "api_token=" not in serialized.lower()
    assert "ZHIFUTONG_API_TOKEN=" not in serialized


def test_platform_operator_pack_validator_accepts_generated_pack(tmp_path):
    pack = load_pack_module()
    validator = load_validator_module()
    output_dir = tmp_path / "operator_pack"
    pack.prepare_operator_pack(output_dir)

    assert validator.validate_operator_pack(output_dir) == []


def test_final_gate_task_status_depends_on_ready_prerequisites():
    pack = load_pack_module()

    assert pack.final_gate_task_status(
        {"overall_status": "ready"},
        {"overall_status": "ready"},
        [],
    ) == "pending"
    assert pack.final_gate_task_status(
        {"overall_status": "pending"},
        {"overall_status": "ready"},
        [],
    ) == "blocked"
    assert pack.final_gate_task_status(
        {"overall_status": "ready"},
        {"overall_status": "ready_with_warnings"},
        [],
    ) == "blocked"
    assert pack.final_gate_task_status(
        {"overall_status": "ready"},
        {"overall_status": "ready"},
        ["training mismatch"],
    ) == "blocked"


def test_platform_operator_pack_validator_rejects_extra_file(tmp_path):
    pack = load_pack_module()
    validator = load_validator_module()
    output_dir = tmp_path / "operator_pack"
    pack.prepare_operator_pack(output_dir)
    (output_dir / "unexpected.txt").write_text("unexpected", encoding="utf-8")

    findings = validator.validate_operator_pack(output_dir)

    assert any(finding.source == "unexpected.txt" and "not declared" in finding.message for finding in findings)


def test_platform_operator_pack_validator_requires_error_codes_doc(tmp_path):
    pack = load_pack_module()
    validator = load_validator_module()
    output_dir = tmp_path / "operator_pack"
    pack.prepare_operator_pack(output_dir)
    manifest_path = output_dir / "OPERATOR_PACK_MANIFEST.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["copied_files"].remove("docs/ERROR_CODES.md")
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    findings = validator.validate_operator_pack(output_dir)

    assert any("copied_files missing required files: docs/ERROR_CODES.md" in finding.message for finding in findings)


def test_platform_operator_pack_validator_requires_api_contract_doc(tmp_path):
    pack = load_pack_module()
    validator = load_validator_module()
    output_dir = tmp_path / "operator_pack"
    pack.prepare_operator_pack(output_dir)
    manifest_path = output_dir / "OPERATOR_PACK_MANIFEST.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["copied_files"].remove("docs/API_CONTRACT.md")
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    findings = validator.validate_operator_pack(output_dir)

    assert any("copied_files missing required files: docs/API_CONTRACT.md" in finding.message for finding in findings)


def test_platform_operator_pack_validator_requires_policy_sync_script(tmp_path):
    pack = load_pack_module()
    validator = load_validator_module()
    output_dir = tmp_path / "operator_pack"
    pack.prepare_operator_pack(output_dir)
    manifest_path = output_dir / "OPERATOR_PACK_MANIFEST.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["copied_files"].remove("excel_dify_project/scripts/sync_policies.py")
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    findings = validator.validate_operator_pack(output_dir)

    assert any(
        "copied_files missing required files: excel_dify_project/scripts/sync_policies.py" in finding.message
        for finding in findings
    )


def test_platform_operator_pack_validator_rejects_missing_doc_reference(tmp_path):
    pack = load_pack_module()
    validator = load_validator_module()
    output_dir = tmp_path / "operator_pack"
    pack.prepare_operator_pack(output_dir)
    readme_path = output_dir / "README.md"
    readme = readme_path.read_text(encoding="utf-8")
    readme_path.write_text(readme + "\n- `docs/MISSING_OPERATOR_DOC.md`\n", encoding="utf-8")

    findings = validator.validate_operator_pack(output_dir)

    assert any("doc reference missing from operator pack: docs/MISSING_OPERATOR_DOC.md" in finding.message for finding in findings)


def test_platform_operator_pack_validator_rejects_tampered_file(tmp_path):
    pack = load_pack_module()
    validator = load_validator_module()
    output_dir = tmp_path / "operator_pack"
    pack.prepare_operator_pack(output_dir)
    (output_dir / "README.md").write_text("tampered", encoding="utf-8")

    findings = validator.validate_operator_pack(output_dir)

    assert any(finding.source == "README.md" and "sha256" in finding.message for finding in findings)


def test_platform_operator_pack_validator_rejects_invalid_task_reference(tmp_path):
    pack = load_pack_module()
    validator = load_validator_module()
    output_dir = tmp_path / "operator_pack"
    pack.prepare_operator_pack(output_dir)
    checklist_path = output_dir / "generated" / "operator_task_checklist.json"
    checklist = json.loads(checklist_path.read_text(encoding="utf-8"))
    checklist["tasks"][0]["evidence"]["configuration_ids"].append("missing_configuration")
    checklist_path.write_text(json.dumps(checklist, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    findings = validator.validate_operator_pack(output_dir)

    assert any("missing_configuration" in finding.message for finding in findings)


def test_platform_operator_pack_validator_rejects_incomplete_task_markdown(tmp_path):
    pack = load_pack_module()
    validator = load_validator_module()
    output_dir = tmp_path / "operator_pack"
    pack.prepare_operator_pack(output_dir)
    markdown_path = output_dir / "generated" / "operator_task_checklist.md"
    markdown_path.write_text("# 智服通平台操作任务清单\n\nmissing tasks\n", encoding="utf-8")

    findings = validator.validate_operator_pack(output_dir)

    assert any("task id missing from markdown" in finding.message for finding in findings)


def test_platform_operator_pack_validator_requires_remote_smoke_security_markers(tmp_path):
    pack = load_pack_module()
    validator = load_validator_module()
    output_dir = tmp_path / "operator_pack"
    pack.prepare_operator_pack(output_dir)
    checklist_path = output_dir / "generated" / "operator_task_checklist.json"
    checklist = json.loads(checklist_path.read_text(encoding="utf-8"))
    remote_task = next(task for task in checklist["tasks"] if task["id"] == "run_remote_smoke")
    remote_task["next_action"] = "远程报告必须为 overall_status=ready。"
    checklist_path.write_text(json.dumps(checklist, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    findings = validator.validate_operator_pack(output_dir)

    assert any("remote smoke task missing security markers" in finding.message for finding in findings)


def test_platform_operator_pack_validator_requires_backend_alignment_marker(tmp_path):
    pack = load_pack_module()
    validator = load_validator_module()
    output_dir = tmp_path / "operator_pack"
    pack.prepare_operator_pack(output_dir)
    checklist_path = output_dir / "generated" / "operator_task_checklist.json"
    checklist = json.loads(checklist_path.read_text(encoding="utf-8"))
    remote_task = next(task for task in checklist["tasks"] if task["id"] == "run_remote_smoke")
    remote_task["next_action"] = remote_task["next_action"].replace("agent.backend_base_url", "backend address")
    checklist_path.write_text(json.dumps(checklist, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    findings = validator.validate_operator_pack(output_dir)

    assert any("remote smoke task missing backend alignment markers" in finding.message for finding in findings)


def test_platform_operator_pack_validator_blocks_final_gate_until_prerequisites_ready(tmp_path):
    pack = load_pack_module()
    validator = load_validator_module()
    output_dir = tmp_path / "operator_pack"
    pack.prepare_operator_pack(output_dir)
    checklist_path = output_dir / "generated" / "operator_task_checklist.json"
    checklist = json.loads(checklist_path.read_text(encoding="utf-8"))
    final_gate_task = next(task for task in checklist["tasks"] if task["id"] == "run_final_product_gate")
    final_gate_task["status"] = "pending"
    checklist_path.write_text(json.dumps(checklist, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    findings = validator.validate_operator_pack(output_dir)

    assert any("final gate task must be blocked until evidence and remote smoke are ready" in finding.message for finding in findings)


def test_platform_operator_pack_validator_rejects_remote_smoke_warning_status(tmp_path):
    pack = load_pack_module()
    validator = load_validator_module()
    output_dir = tmp_path / "operator_pack"
    pack.prepare_operator_pack(output_dir)
    checklist_path = output_dir / "generated" / "operator_task_checklist.json"
    checklist = json.loads(checklist_path.read_text(encoding="utf-8"))
    remote_task = next(task for task in checklist["tasks"] if task["id"] == "run_remote_smoke")
    remote_task["next_action"] = remote_task["next_action"].replace(
        "overall_status=ready",
        "overall_status=ready_with_warnings",
    )
    checklist_path.write_text(json.dumps(checklist, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    findings = validator.validate_operator_pack(output_dir)

    assert any("remote smoke task must require overall_status=ready" in finding.message for finding in findings)
    assert any("remote smoke task must not allow ready_with_warnings" in finding.message for finding in findings)


def test_platform_operator_pack_validator_rejects_remote_smoke_warning_status_in_markdown(tmp_path):
    pack = load_pack_module()
    validator = load_validator_module()
    output_dir = tmp_path / "operator_pack"
    pack.prepare_operator_pack(output_dir)
    markdown_path = output_dir / "generated" / "operator_task_checklist.md"
    markdown = markdown_path.read_text(encoding="utf-8").replace(
        "overall_status=ready",
        "overall_status=ready_with_warnings",
    )
    markdown_path.write_text(markdown, encoding="utf-8")

    findings = validator.validate_operator_pack(output_dir)

    assert any("remote smoke markdown must require overall_status=ready" in finding.message for finding in findings)
    assert any("remote smoke markdown must not allow ready_with_warnings" in finding.message for finding in findings)


def test_platform_operator_pack_validator_rejects_action_plan_without_archive_blocker(tmp_path):
    pack = load_pack_module()
    validator = load_validator_module()
    output_dir = tmp_path / "operator_pack"
    pack.prepare_operator_pack(output_dir)
    plan_path = output_dir / "generated" / "readiness_action_plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    final_action = next(action for action in plan["next_actions"] if action["id"] == "run_final_readiness_and_gate")
    final_action["blocked_by"] = [
        blocker for blocker in final_action["blocked_by"] if blocker != "archive_remote_smoke"
    ]
    plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    findings = validator.validate_operator_pack(output_dir)

    assert any("final readiness action must be blocked by archive_remote_smoke" in finding.message for finding in findings)


def test_platform_operator_pack_validator_rejects_action_plan_sensitive_values(tmp_path):
    pack = load_pack_module()
    validator = load_validator_module()
    output_dir = tmp_path / "operator_pack"
    pack.prepare_operator_pack(output_dir)
    plan_path = output_dir / "generated" / "readiness_action_plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    query_name = "api_" + "token"
    token_value = "real" + "prod" + "token" + "123"
    plan["next_actions"][0]["commands"].append(f"curl https://demo.example/callback?{query_name}={token_value}")
    plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    findings = validator.validate_operator_pack(output_dir)

    assert any("readiness action plan contains a sensitive value pattern" in finding.message for finding in findings)


def test_platform_operator_pack_validator_rejects_invalid_deployment_profile_matrix(tmp_path):
    pack = load_pack_module()
    validator = load_validator_module()
    output_dir = tmp_path / "operator_pack"
    pack.prepare_operator_pack(output_dir)
    matrix_path = output_dir / "generated" / "deployment_profile_matrix.json"
    matrix = json.loads(matrix_path.read_text(encoding="utf-8"))
    matrix["profiles"] = [profile for profile in matrix["profiles"] if profile["id"] != "platform"]
    matrix["profiles"][0]["recommended_command"] = "./scripts/audit_deployment_config.py --profile public"
    token_key = "ZHIFUTONG_" + "API_TOKEN"
    matrix["profiles"][0]["must_fix_before_use"].append(f"{token_key}=leaked-secret-value-123456")
    matrix["profiles"][0]["must_fix_before_use"].append("X-Zhifutong-Identity-Signature: sha256=" + "a" * 64)
    matrix_path.write_text(json.dumps(matrix, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    findings = validator.validate_operator_pack(output_dir)

    assert any("deployment profiles missing required ids: platform" in finding.message for finding in findings)
    assert any("recommended_command must run audit_deployment_config.py for this profile" in finding.message for finding in findings)
    assert any("sensitive value pattern" in finding.message for finding in findings)


def test_platform_operator_pack_validator_rejects_evidence_starter_commit_mismatch(tmp_path):
    pack = load_pack_module()
    validator = load_validator_module()
    output_dir = tmp_path / "operator_pack"
    pack.prepare_operator_pack(output_dir)
    starter_path = output_dir / "generated" / "platform_evidence_starter" / "evidence.json"
    starter = json.loads(starter_path.read_text(encoding="utf-8"))
    starter["agent"]["repo_commit"] = "different"
    starter_path.write_text(json.dumps(starter, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    findings = validator.validate_operator_pack(output_dir)

    assert any("agent.repo_commit must match operator pack git_commit" in finding.message for finding in findings)


def test_platform_operator_pack_validator_requires_evidence_starter_backend_field(tmp_path):
    pack = load_pack_module()
    validator = load_validator_module()
    output_dir = tmp_path / "operator_pack"
    pack.prepare_operator_pack(output_dir)
    starter_path = output_dir / "generated" / "platform_evidence_starter" / "evidence.json"
    starter = json.loads(starter_path.read_text(encoding="utf-8"))
    starter["agent"].pop("backend_base_url")
    starter_path.write_text(json.dumps(starter, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    findings = validator.validate_operator_pack(output_dir)

    assert any("agent.backend_base_url is required" in finding.message for finding in findings)


def test_platform_operator_pack_validator_rejects_prefilled_starter_backend_url(tmp_path):
    pack = load_pack_module()
    validator = load_validator_module()
    output_dir = tmp_path / "operator_pack"
    pack.prepare_operator_pack(output_dir)
    starter_path = output_dir / "generated" / "platform_evidence_starter" / "evidence.json"
    starter = json.loads(starter_path.read_text(encoding="utf-8"))
    starter["agent"]["backend_base_url"] = "https://demo.example.edu"
    starter_path.write_text(json.dumps(starter, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    findings = validator.validate_operator_pack(output_dir)

    assert any("agent.backend_base_url must start empty" in finding.message for finding in findings)


def test_prepare_platform_operator_pack_refuses_existing_output_without_force(tmp_path):
    pack = load_pack_module()
    output_dir = tmp_path / "operator_pack"
    output_dir.mkdir()
    (output_dir / "existing.txt").write_text("keep", encoding="utf-8")

    try:
        pack.prepare_operator_pack(output_dir)
    except FileExistsError as exc:
        assert "--force" in str(exc)
    else:
        raise AssertionError("existing operator pack must require --force")


def test_prepare_platform_operator_pack_force_overwrites_existing_output(tmp_path):
    pack = load_pack_module()
    output_dir = tmp_path / "operator_pack"
    output_dir.mkdir()
    (output_dir / "existing.txt").write_text("remove", encoding="utf-8")

    result = pack.prepare_operator_pack(output_dir, force=True)

    assert result["overall_status"] == "operator_action_required"
    assert not (output_dir / "existing.txt").exists()
    assert (output_dir / "README.md").is_file()


def test_prepare_platform_operator_pack_cli(tmp_path):
    output_dir = tmp_path / "operator_pack"
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_PATH),
            "--output-dir",
            str(output_dir),
        ],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Platform operator pack written" in result.stdout
    assert (output_dir / "README.md").is_file()
    assert (output_dir / "OPERATOR_PACK_MANIFEST.json").is_file()


def test_platform_operator_pack_validator_cli(tmp_path):
    pack = load_pack_module()
    output_dir = tmp_path / "operator_pack"
    pack.prepare_operator_pack(output_dir)

    result = subprocess.run(
        [sys.executable, str(VALIDATOR_PATH), str(output_dir)],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Platform operator pack validation passed" in result.stdout
