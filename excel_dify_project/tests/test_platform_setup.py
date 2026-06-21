import importlib.util
import json
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "validate_platform_setup.py"
CONFIG_PATH = REPO_ROOT / "docs" / "platform" / "app_config.json"


def load_setup_module():
    spec = importlib.util.spec_from_file_location("validate_platform_setup", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_platform_setup_package_passes_validation():
    result = subprocess.run(
        [sys.executable, str(SCRIPT_PATH)],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Platform setup validation passed" in result.stdout


def test_platform_setup_references_manifest_plugins_and_code_blocks():
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    plugin_ids = {plugin["id"] for plugin in config["plugins"]}
    intent_plugin_ids = {intent["plugin_id"] for intent in config["workflow"]["intents"]}
    code_block_ids = {block["id"] for block in config["code_blocks"]}
    intent_code_blocks = {intent["code_block"] for intent in config["workflow"]["intents"]}
    acceptance = config["acceptance"]

    assert plugin_ids == {"employment_analyze", "notice_generate", "consult_ask"}
    assert intent_plugin_ids <= plugin_ids
    assert intent_code_blocks <= code_block_ids
    assert "--backend-base-url https://your-demo-domain.example" in acceptance["evidence_init_command"]
    assert "--base-url https://your-demo-domain.example" in acceptance["remote_smoke_command"]
    assert "record_remote_smoke_evidence.py" in acceptance["remote_smoke_evidence_command"]
    assert "--require-clean" in acceptance["final_readiness_command"]
    assert "final_product_gate.py" in acceptance["final_gate_command"]
    for block in config["code_blocks"]:
        path = REPO_ROOT / block["path"]
        assert path.is_file()
        content = path.read_text(encoding="utf-8")
        assert "<?php" in content
        assert "json_encode" in content


def test_platform_setup_rejects_unknown_plugin(tmp_path):
    setup = load_setup_module()
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    config["plugins"][0]["id"] = "unknown_plugin"
    bad_config = tmp_path / "bad_app_config.json"
    bad_config.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")

    errors = setup.validate_platform_setup(bad_config)

    assert any("missing required ids" in error for error in errors)
    assert any("absent from plugin manifest" in error for error in errors)


def test_platform_setup_rejects_literal_sensitive_values(tmp_path):
    setup = load_setup_module()
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    config["app"]["opening_message"] = "联系电话 " + "13800138000"
    bad_config = tmp_path / "bad_app_config.json"
    bad_config.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")

    errors = setup.validate_platform_setup(bad_config)

    assert any("phone_number" in error for error in errors)


def test_platform_setup_rejects_incomplete_acceptance_commands(tmp_path):
    setup = load_setup_module()
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    config["acceptance"]["remote_smoke_command"] = (
        "cd excel_dify_project && ./scripts/remote_platform_smoke.py --base-url https://your-demo-domain.example"
    )
    bad_config = tmp_path / "bad_app_config.json"
    bad_config.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")

    errors = setup.validate_platform_setup(bad_config)

    assert any("acceptance.remote_smoke_command missing command markers" in error for error in errors)
    assert any("--token-env ZHIFUTONG_API_TOKEN" in error for error in errors)
    assert any("--identity-secret-env ZHIFUTONG_IDENTITY_CONTEXT_SECRET" in error for error in errors)
