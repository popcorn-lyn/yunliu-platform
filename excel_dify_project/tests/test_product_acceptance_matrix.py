import importlib.util
import json
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "validate_product_acceptance_matrix.py"
MATRIX_PATH = REPO_ROOT / "docs" / "platform" / "product_acceptance_matrix.json"


def load_matrix_module():
    spec = importlib.util.spec_from_file_location("validate_product_acceptance_matrix", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_product_acceptance_matrix_passes_validation():
    validator = load_matrix_module()

    errors = validator.validate_product_acceptance_matrix()

    assert errors == []


def test_product_acceptance_matrix_cli_runs():
    result = subprocess.run(
        [sys.executable, str(SCRIPT_PATH)],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Product acceptance matrix validation passed." in result.stdout


def test_product_acceptance_matrix_rejects_missing_required_case(tmp_path):
    data = json.loads(MATRIX_PATH.read_text(encoding="utf-8"))
    data["acceptance_cases"] = [
        item for item in data["acceptance_cases"] if item["id"] != "team_permission_boundary"
    ]
    matrix = tmp_path / "product_acceptance_matrix.json"
    matrix.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    validator = load_matrix_module()
    errors = validator.validate_product_acceptance_matrix(matrix)

    assert any("team_permission_boundary" in error for error in errors)


def test_product_acceptance_matrix_rejects_unknown_evidence_ref(tmp_path):
    data = json.loads(MATRIX_PATH.read_text(encoding="utf-8"))
    data["acceptance_cases"][0]["evidence_refs"].append("acceptance_cases.fake_case")
    matrix = tmp_path / "product_acceptance_matrix.json"
    matrix.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    validator = load_matrix_module()
    errors = validator.validate_product_acceptance_matrix(matrix)

    assert any("acceptance_cases.fake_case" in error for error in errors)


def test_product_acceptance_matrix_requires_matching_evidence_case_ref(tmp_path):
    data = json.loads(MATRIX_PATH.read_text(encoding="utf-8"))
    case = data["acceptance_cases"][0]
    case["evidence_refs"] = [
        ref for ref in case["evidence_refs"] if ref != f"acceptance_cases.{case['id']}"
    ]
    matrix = tmp_path / "product_acceptance_matrix.json"
    matrix.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    validator = load_matrix_module()
    errors = validator.validate_product_acceptance_matrix(matrix)

    assert any(f"acceptance_cases.{case['id']}" in error for error in errors)


def test_product_acceptance_matrix_requires_operational_surface_controls(tmp_path):
    data = json.loads(MATRIX_PATH.read_text(encoding="utf-8"))
    case = next(
        item
        for item in data["acceptance_cases"]
        if item["id"] == "remote_plugin_chain_and_final_gate"
    )
    case["expected_user_outcome"] = [
        item
        for item in case["expected_user_outcome"]
        if "/openapi.json" not in item and "/audit/events" not in item
    ]
    case["automated_checks"] = [
        item
        for item in case["automated_checks"]
        if item
        not in {
            "remote_platform_smoke.py.operational_surfaces_require_token",
            "remote_platform_smoke.py.download_endpoint_requires_token",
            "remote_platform_smoke.py.download_endpoint_allows_token",
            "remote_platform_smoke.py.audit_events_requires_auditor",
            "remote_platform_smoke.py.notice_sensitive_redaction",
            "remote_platform_smoke.py.consult_sensitive_redaction",
        }
    ]
    matrix = tmp_path / "product_acceptance_matrix.json"
    matrix.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    validator = load_matrix_module()
    errors = validator.validate_product_acceptance_matrix(matrix)

    assert any("remote operational surface auth controls" in error for error in errors)
    assert any("operational_surfaces_require_token" in error for error in errors)
    assert any("download_endpoint_requires_token" in error for error in errors)
    assert any("download_endpoint_allows_token" in error for error in errors)
    assert any("audit_events_requires_auditor" in error for error in errors)
    assert any("notice_sensitive_redaction" in error for error in errors)
    assert any("consult_sensitive_redaction" in error for error in errors)


def test_product_acceptance_matrix_requires_backend_alignment_controls(tmp_path):
    data = json.loads(MATRIX_PATH.read_text(encoding="utf-8"))
    case = next(
        item
        for item in data["acceptance_cases"]
        if item["id"] == "remote_plugin_chain_and_final_gate"
    )
    case["expected_user_outcome"] = [
        item
        for item in case["expected_user_outcome"]
        if "agent.backend_base_url" not in item
    ]
    case["risk_controls"] = [
        item
        for item in case["risk_controls"]
        if "agent.backend_base_url" not in item and "reports/remote_smoke.json" not in item
    ]
    case["owner_verification"] = "保存最终 readiness 和 final gate 报告。"
    matrix = tmp_path / "product_acceptance_matrix.json"
    matrix.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    validator = load_matrix_module()
    errors = validator.validate_product_acceptance_matrix(matrix)

    assert any("remote evidence backend alignment" in error for error in errors)
    assert any("agent.backend_base_url" in error for error in errors)
    assert any("reports/remote_smoke.json" in error for error in errors)
