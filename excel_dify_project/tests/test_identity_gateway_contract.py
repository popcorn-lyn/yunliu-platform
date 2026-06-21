import importlib.util
import json
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "validate_identity_gateway_contract.py"
CONTRACT_PATH = REPO_ROOT / "docs" / "platform" / "identity_gateway_contract.json"


def load_validator_module():
    spec = importlib.util.spec_from_file_location("validate_identity_gateway_contract", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_identity_gateway_contract_matches_backend_security_constants():
    validator = load_validator_module()

    errors = validator.validate_identity_gateway_contract(CONTRACT_PATH)

    assert errors == []
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    context = contract["signed_identity_context"]
    assert context["payload_header"] == "X-Zhifutong-Identity"
    assert context["signature_header"] == "X-Zhifutong-Identity-Signature"
    assert context["max_ttl_seconds"] == 86400
    assert set(contract["signed_identity_context"]["payload_fields"]["role"]["allowed_values"]) == {
        "admin",
        "employment_admin",
        "college_operator",
        "consult_admin",
        "auditor",
    }


def test_identity_gateway_contract_cli_passes():
    result = subprocess.run(
        [sys.executable, str(SCRIPT_PATH)],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Identity gateway contract validation passed" in result.stdout


def test_identity_gateway_contract_validator_rejects_tampering_and_secret_values(tmp_path):
    validator = load_validator_module()
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    contract["signed_identity_context"]["payload_fields"]["role"]["allowed_values"].remove("auditor")
    suspicious_token = "Authorization: " + "Bearer " + "leaked-token-value-123456"
    contract["gateway_security_checks"][0]["requirement"] += f" {suspicious_token}"
    tampered_path = tmp_path / "identity_gateway_contract.json"
    tampered_path.write_text(json.dumps(contract, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    errors = validator.validate_identity_gateway_contract(tampered_path)

    assert any("allowed_values must match backend VALID_ROLES" in error for error in errors)
    assert any("sensitive-looking value" in error for error in errors)
