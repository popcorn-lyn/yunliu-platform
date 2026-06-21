import importlib.util
import json
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "validate_knowledge_base_manifest.py"
MANIFEST_PATH = REPO_ROOT / "docs" / "platform" / "knowledge_base_manifest.json"


def load_validator_module():
    spec = importlib.util.spec_from_file_location("validate_knowledge_base_manifest", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_knowledge_base_manifest_matches_platform_app_config():
    validator = load_validator_module()

    errors = validator.validate_knowledge_base_manifest(MANIFEST_PATH)

    assert errors == []
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert manifest["schema_version"] == "zhifutong.knowledge_base_manifest.v1"
    assert manifest["name"] == "智服通知识库"
    assert [folder["name"] for folder in manifest["folders"]] == [
        "01_就业手续",
        "02_学生服务中心FAQ",
        "03_材料模板",
        "04_演示样例",
    ]
    assert manifest["source_governance"]["policy_sources"] == "docs/policy_sources.json"
    assert manifest["source_governance"]["sync_helper"] == "excel_dify_project/scripts/sync_policies.py"
    assert manifest["acceptance_mapping"]["configuration_evidence_id"] == "knowledge_base"
    assert manifest["does_not_include_private_materials"] is True


def test_knowledge_base_manifest_cli_passes():
    result = subprocess.run(
        [sys.executable, str(SCRIPT_PATH)],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Knowledge-base manifest validation passed" in result.stdout


def test_knowledge_base_manifest_validator_rejects_drift_and_sensitive_values(tmp_path):
    validator = load_validator_module()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    manifest["folders"][0]["name"] = "01_就业手续_错误"
    suspicious_email = "contact" + "@example.com"
    manifest["privacy_requirements"].append(f"联系邮箱 {suspicious_email}")
    tampered_path = tmp_path / "knowledge_base_manifest.json"
    tampered_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    errors = validator.validate_knowledge_base_manifest(tampered_path)

    assert any("folders names must match" in error for error in errors)
    assert any("sensitive-looking value" in error for error in errors)
