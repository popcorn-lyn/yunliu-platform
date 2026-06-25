import re
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
DOC_REFERENCE_PATTERN = re.compile(r"(?<![A-Za-z0-9_./-])(docs/[A-Za-z0-9_./-]+)")
OPTIONAL_DOC_REFERENCES = {
    "docs/policy_sources.json",
}
DOC_TEXT_SUFFIXES = {".json", ".md", ".txt", ".yaml", ".yml"}


def normalized_doc_references(text: str) -> set[str]:
    references: set[str] = set()
    for match in DOC_REFERENCE_PATTERN.finditer(text):
        reference = match.group(1).rstrip(".,，。；;:：)）]】'\"`")
        if Path(reference).suffix:
            references.add(reference)
    return references


def test_local_check_script_runs_all_quality_gates():
    script = PROJECT_ROOT / "scripts" / "check.sh"
    content = script.read_text(encoding="utf-8")

    assert script.exists()
    assert "set -euo pipefail" in content
    assert '"$PYTHON_BIN" -m pytest' in content
    assert '"$PYTHON_BIN" -m compileall main.py mainback.py zhifutong' in content
    assert 'scripts/validate_training_alignment.py' in content
    assert 'scripts/validate_product_acceptance_matrix.py' in content
    assert 'scripts/validate_env_template.py' in content
    assert 'scripts/validate_frontend_dist.py' in content
    assert 'scripts/validate_platform_setup.py' in content
    assert 'scripts/validate_platform_contract.py' in content
    assert 'scripts/validate_identity_gateway_contract.py' in content
    assert 'scripts/validate_knowledge_base_manifest.py' in content
    assert 'scripts/validate_dify_workflow_blueprint.py' in content
    assert 'scripts/audit_deployment_config.py --profile local' in content
    assert 'scripts/prepare_platform_operator_pack.py --output-dir /tmp/zhifutong_platform_operator_pack --force' in content
    assert 'scripts/validate_platform_operator_pack.py /tmp/zhifutong_platform_operator_pack' in content
    assert (
        'scripts/platform_readiness.py --output /tmp/zhifutong_platform_readiness.json '
        '--action-plan-output /tmp/zhifutong_platform_readiness_actions.md'
    ) in content
    assert 'scripts/build_release_package.py --allow-dirty --output "$CHECK_RELEASE_PACKAGE"' in content
    assert 'scripts/verify_release_package.py "$CHECK_RELEASE_PACKAGE" --manifest "$REPO_DIR/docs/release_manifest.json"' in content
    assert 'scripts/verify_final_artifacts.py "$CHECK_RELEASE_PACKAGE"' in content
    assert "node --check static/app.js" in content
    assert "bash -n start.sh" in content
    assert "json.tool" in content
    assert "workflow_blueprint.json" in content


def test_github_actions_builds_frontend_and_rejects_dist_drift():
    workflow = REPO_ROOT / ".github" / "workflows" / "python-ci.yml"
    content = workflow.read_text(encoding="utf-8")

    assert "Build frontend and verify committed dist" in content
    assert "npm ci" in content
    assert "npm run build" in content
    assert 'git status --porcelain -- dist' in content
    assert "git status --short -- dist" in content
    assert "exit 1" in content


def test_release_preflight_script_is_available_for_public_submission():
    script = PROJECT_ROOT / "scripts" / "preflight_release.py"
    deploy_audit_script = PROJECT_ROOT / "scripts" / "audit_deployment_config.py"
    env_template_script = PROJECT_ROOT / "scripts" / "validate_env_template.py"
    content = script.read_text(encoding="utf-8")
    deploy_audit_content = deploy_audit_script.read_text(encoding="utf-8")
    env_template_content = env_template_script.read_text(encoding="utf-8")

    assert script.exists()
    assert deploy_audit_script.exists()
    assert env_template_script.exists()
    assert "Release preflight checks" in content
    assert "--require-clean" in content
    assert "git_tracked_files" in content
    assert "Audit Zhifutong deployment environment" in deploy_audit_content
    assert "--profile" in deploy_audit_content
    assert "public" in deploy_audit_content
    assert "Validate the publishable Zhifutong environment template" in env_template_content
    assert "REQUIRED_KEYS" in env_template_content


def test_release_package_script_and_manifest_are_available():
    script = PROJECT_ROOT / "scripts" / "build_release_package.py"
    gate_script = PROJECT_ROOT / "scripts" / "final_product_gate.py"
    verify_script = PROJECT_ROOT / "scripts" / "verify_final_artifacts.py"
    package_verify_script = PROJECT_ROOT / "scripts" / "verify_release_package.py"
    frontend_dist_script = PROJECT_ROOT / "scripts" / "validate_frontend_dist.py"
    manifest = REPO_ROOT / "docs" / "release_manifest.json"
    content = script.read_text(encoding="utf-8")
    gate_content = gate_script.read_text(encoding="utf-8")
    verify_content = verify_script.read_text(encoding="utf-8")
    package_verify_content = package_verify_script.read_text(encoding="utf-8")
    frontend_dist_content = frontend_dist_script.read_text(encoding="utf-8")

    assert script.exists()
    assert gate_script.exists()
    assert verify_script.exists()
    assert package_verify_script.exists()
    assert frontend_dist_script.exists()
    assert manifest.exists()
    assert "Build a curated Zhifutong release package" in content
    assert "select_release_files" in content
    assert "RELEASE_CONTENTS.json" in content
    assert "--evidence" in content
    assert "--remote-smoke" in content
    assert "Run the final Zhifutong product gate" in gate_content
    assert "build_release_package.py" in gate_content
    assert "Scan final Zhifutong artifacts for token and secret leakage" in verify_content
    assert "Verify a Zhifutong release zip" in package_verify_content
    assert "RELEASE_CONTENTS.json" in package_verify_content
    assert "Validate the built Vue frontend dist before release" in frontend_dist_content
    assert "validate_frontend_dist" in frontend_dist_content


def test_platform_evidence_validator_and_template_are_available():
    script = PROJECT_ROOT / "scripts" / "validate_platform_evidence.py"
    init_script = PROJECT_ROOT / "scripts" / "init_platform_evidence.py"
    report_script = PROJECT_ROOT / "scripts" / "platform_evidence_report.py"
    record_script = PROJECT_ROOT / "scripts" / "record_remote_smoke_evidence.py"
    template = REPO_ROOT / "docs" / "platform" / "evidence_template.json"
    doc = REPO_ROOT / "docs" / "PLATFORM_ACCEPTANCE_EVIDENCE.md"
    content = script.read_text(encoding="utf-8")
    init_content = init_script.read_text(encoding="utf-8")
    report_content = report_script.read_text(encoding="utf-8")
    record_content = record_script.read_text(encoding="utf-8")

    assert script.exists()
    assert init_script.exists()
    assert report_script.exists()
    assert record_script.exists()
    assert template.exists()
    assert doc.exists()
    assert "Validate platform configuration evidence" in content
    assert "REQUIRED_CONFIGURATION_IDS" in content
    assert "security_confirmations" in content
    assert "Initialize a local platform evidence package" in init_content
    assert "screenshot_manifest.md" in init_content
    assert "Generate a platform evidence gap report" in report_content
    assert "--fail-on-incomplete" in report_content
    assert "Record a validated remote smoke report" in record_content
    assert "remote_plugin_chain_and_final_gate" in record_content


def test_platform_readiness_script_and_doc_are_available():
    script = PROJECT_ROOT / "scripts" / "platform_readiness.py"
    doc = REPO_ROOT / "docs" / "PLATFORM_READINESS.md"
    content = script.read_text(encoding="utf-8")
    doc_content = doc.read_text(encoding="utf-8")

    assert script.exists()
    assert doc.exists()
    assert "Generate a platform product readiness report" in content
    assert "build_readiness_report" in content
    assert "render_action_plan_markdown" in content
    assert "--action-plan-output" in content
    assert "--action-plan-output" in doc_content
    assert "repo_ready_platform_pending" in content
    assert "--require-remote-smoke" in content


def test_remote_platform_smoke_script_and_doc_are_available():
    script = PROJECT_ROOT / "scripts" / "remote_platform_smoke.py"
    record_script = PROJECT_ROOT / "scripts" / "record_remote_smoke_evidence.py"
    doc = REPO_ROOT / "docs" / "PLATFORM_REMOTE_SMOKE.md"
    readiness_doc = REPO_ROOT / "docs" / "PLATFORM_READINESS.md"
    competition_doc = REPO_ROOT / "docs" / "COMPETITION_PACKAGE.md"
    content = script.read_text(encoding="utf-8")
    record_content = record_script.read_text(encoding="utf-8")
    doc_content = doc.read_text(encoding="utf-8")
    readiness_content = readiness_doc.read_text(encoding="utf-8")
    competition_content = competition_doc.read_text(encoding="utf-8")

    assert script.exists()
    assert record_script.exists()
    assert doc.exists()
    assert readiness_doc.exists()
    assert competition_doc.exists()
    assert "Smoke test a deployed Zhifutong backend" in content
    assert "run_remote_smoke" in content
    assert "Record a validated remote smoke report" in record_content
    assert "record_remote_smoke_evidence.py" in doc_content
    assert "operational_surfaces_require_token" in content
    assert "download_endpoint_requires_token" in content
    assert "download_endpoint_allows_token" in content
    assert "audit_events_requires_auditor" in content
    assert "notice_sensitive_redaction" in content
    assert "consult_sensitive_redaction" in content
    assert "audit_events_requires_auditor" in doc_content
    assert "download_endpoint_allows_token" in doc_content
    assert "notice_sensitive_redaction" in doc_content
    assert "consult_sensitive_redaction" in doc_content
    for protected_path in ("/files", "/docs", "/redoc", "/openapi.json", "/download/", "/audit/events"):
        assert protected_path in content
        assert protected_path in doc_content
        assert protected_path in readiness_content
    assert "带 token xlsx 下载可用性" in competition_content
    assert "platform token" not in content.lower()


def test_platform_setup_package_validator_and_doc_are_available():
    script = PROJECT_ROOT / "scripts" / "validate_platform_setup.py"
    contract_script = PROJECT_ROOT / "scripts" / "validate_platform_contract.py"
    identity_contract_script = PROJECT_ROOT / "scripts" / "validate_identity_gateway_contract.py"
    knowledge_base_script = PROJECT_ROOT / "scripts" / "validate_knowledge_base_manifest.py"
    dify_validator_script = PROJECT_ROOT / "scripts" / "validate_dify_workflow_blueprint.py"
    alignment_script = PROJECT_ROOT / "scripts" / "validate_training_alignment.py"
    acceptance_script = PROJECT_ROOT / "scripts" / "validate_product_acceptance_matrix.py"
    export_script = PROJECT_ROOT / "scripts" / "export_platform_setup_bundle.py"
    operator_pack_script = PROJECT_ROOT / "scripts" / "prepare_platform_operator_pack.py"
    operator_pack_validator_script = PROJECT_ROOT / "scripts" / "validate_platform_operator_pack.py"
    config = REPO_ROOT / "docs" / "platform" / "app_config.json"
    identity_contract = REPO_ROOT / "docs" / "platform" / "identity_gateway_contract.json"
    knowledge_base_manifest = REPO_ROOT / "docs" / "platform" / "knowledge_base_manifest.json"
    alignment_matrix = REPO_ROOT / "docs" / "platform" / "training_alignment.json"
    acceptance_matrix = REPO_ROOT / "docs" / "platform" / "product_acceptance_matrix.json"
    alignment_doc = REPO_ROOT / "docs" / "PLATFORM_TRAINING_ALIGNMENT.md"
    acceptance_doc = REPO_ROOT / "docs" / "PRODUCT_ACCEPTANCE_MATRIX.md"
    doc = REPO_ROOT / "docs" / "PLATFORM_SETUP_PACKAGE.md"
    identity_doc = REPO_ROOT / "docs" / "PLATFORM_IDENTITY_GATEWAY.md"
    content = script.read_text(encoding="utf-8")
    contract_content = contract_script.read_text(encoding="utf-8")
    identity_contract_content = identity_contract_script.read_text(encoding="utf-8")
    knowledge_base_content = knowledge_base_script.read_text(encoding="utf-8")
    dify_validator_content = dify_validator_script.read_text(encoding="utf-8")
    alignment_content = alignment_script.read_text(encoding="utf-8")
    acceptance_content = acceptance_script.read_text(encoding="utf-8")
    export_content = export_script.read_text(encoding="utf-8")
    operator_pack_content = operator_pack_script.read_text(encoding="utf-8")
    operator_pack_validator_content = operator_pack_validator_script.read_text(encoding="utf-8")

    assert script.exists()
    assert contract_script.exists()
    assert identity_contract_script.exists()
    assert knowledge_base_script.exists()
    assert dify_validator_script.exists()
    assert alignment_script.exists()
    assert acceptance_script.exists()
    assert export_script.exists()
    assert operator_pack_script.exists()
    assert operator_pack_validator_script.exists()
    assert config.exists()
    assert identity_contract.exists()
    assert knowledge_base_manifest.exists()
    assert alignment_matrix.exists()
    assert acceptance_matrix.exists()
    assert alignment_doc.exists()
    assert acceptance_doc.exists()
    assert doc.exists()
    assert identity_doc.exists()
    assert "Validate the copy-paste platform setup package" in content
    assert "Validate platform plugin contracts" in contract_content
    assert "validate_platform_contract" in contract_content
    assert "Validate the Zhifutong platform identity gateway contract" in identity_contract_content
    assert "validate_identity_gateway_contract" in identity_contract_content
    assert "Validate the Zhifutong platform knowledge-base manifest" in knowledge_base_content
    assert "validate_knowledge_base_manifest" in knowledge_base_content
    assert "Validate the repository Dify workflow blueprint" in dify_validator_content
    assert "validate_blueprint" in dify_validator_content
    assert "REQUIRED_PLUGIN_IDS" in content
    assert "REQUIRED_CODE_BLOCKS" in content
    assert "Validate alignment with the DLUT agent platform training requirements" in alignment_content
    assert "REQUIRED_REQUIREMENT_IDS" in alignment_content
    assert "Validate the Zhifutong product acceptance matrix" in acceptance_content
    assert "REQUIRED_CASE_IDS" in acceptance_content
    assert "Export a single copy-paste platform setup bundle" in export_content
    assert "render_code_blocks" in export_content
    assert "Prepare a platform operator pack" in operator_pack_content
    assert "OPERATOR_PACK_MANIFEST.json" in operator_pack_content
    assert "Validate a generated Zhifutong platform operator pack" in operator_pack_validator_content
    assert "validate_operator_pack" in operator_pack_validator_content


def test_delivery_docs_include_operator_readiness_action_plan():
    handover = (REPO_ROOT / "docs" / "HANDOVER.md").read_text(encoding="utf-8")
    final_checklist = (REPO_ROOT / "docs" / "FINAL_DELIVERY_CHECKLIST.md").read_text(encoding="utf-8")
    operator_pack = (REPO_ROOT / "docs" / "PLATFORM_OPERATOR_PACK.md").read_text(encoding="utf-8")

    for content in (handover, final_checklist, operator_pack):
        assert "generated/readiness_action_plan.md" in content
        assert "generated/readiness_action_plan.json" in content

    assert "上线行动清单" in handover
    assert "readiness 上线行动清单" in handover
    assert "平台操作包校验" in final_checklist
    assert "当前上线阻塞点" in operator_pack


def test_handover_does_not_hardcode_pytest_pass_count():
    handover = (REPO_ROOT / "docs" / "HANDOVER.md").read_text(encoding="utf-8")

    assert not re.search(r"pytest`? 当前为 `?\d+ passed", handover)
    assert "./scripts/check.sh" in handover
    assert "实时命令输出为准" in handover


def test_github_actions_uses_shared_check_script_and_dependency_cache():
    workflow = (REPO_ROOT / ".github" / "workflows" / "python-ci.yml").read_text(encoding="utf-8")

    assert "name: Zhifutong CI" in workflow
    assert "permissions:" in workflow
    assert "pull-requests: read" in workflow
    assert "branches:" in workflow
    assert "- lianghao" in workflow
    assert "- platform-agent-alignment" in workflow
    assert "dependency-review:" in workflow
    assert "actions/dependency-review-action@v4" in workflow
    assert "fail-on-severity: high" in workflow
    assert "actions/setup-python@v5" in workflow
    assert 'cache: "pip"' in workflow
    assert "actions/setup-node@v4" in workflow
    assert "node-version: \"20\"" in workflow
    assert "python -m pip install -r requirements-dev.txt" in workflow
    assert "run: ./scripts/check.sh" in workflow


def test_dependabot_tracks_runtime_and_ci_dependencies():
    config_path = REPO_ROOT / ".github" / "dependabot.yml"
    content = config_path.read_text(encoding="utf-8")

    assert config_path.exists()
    assert "version: 2" in content
    assert 'package-ecosystem: "pip"' in content
    assert 'directory: "/excel_dify_project"' in content
    assert 'package-ecosystem: "npm"' in content
    assert 'directory: "/excel_dify_project/frontend"' in content
    assert 'package-ecosystem: "github-actions"' in content
    assert 'directory: "/"' in content
    assert 'interval: "weekly"' in content
    assert 'timezone: "Asia/Shanghai"' in content
    assert '"security"' in content


def test_delivery_docs_reference_existing_repo_docs():
    missing: list[str] = []
    for path in sorted((REPO_ROOT / "docs").rglob("*")):
        if not path.is_file() or path.suffix.lower() not in DOC_TEXT_SUFFIXES:
            continue
        text = path.read_text(encoding="utf-8")
        source = str(path.relative_to(REPO_ROOT))
        for reference in sorted(normalized_doc_references(text)):
            if reference in OPTIONAL_DOC_REFERENCES:
                continue
            if not (REPO_ROOT / reference).exists():
                missing.append(f"{source} -> {reference}")

    assert missing == []
