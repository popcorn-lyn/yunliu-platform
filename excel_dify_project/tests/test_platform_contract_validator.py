import importlib.util
import json
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "validate_platform_contract.py"
MANIFEST_PATH = REPO_ROOT / "docs" / "platform" / "plugin_manifest.json"
OPENAPI_PATH = REPO_ROOT / "docs" / "platform" / "openapi.json"


def load_contract_module():
    spec = importlib.util.spec_from_file_location("validate_platform_contract", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def write_json(tmp_path: Path, name: str, data: dict) -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def test_platform_contract_validator_passes_current_contract():
    validator = load_contract_module()

    errors = validator.validate_platform_contract()

    assert errors == []


def test_platform_contract_validator_cli_passes_current_contract():
    result = subprocess.run(
        [sys.executable, str(SCRIPT_PATH)],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Platform contract validation passed" in result.stdout


def test_platform_contract_validator_rejects_openapi_missing_plugin_path(tmp_path):
    validator = load_contract_module()
    openapi = json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))
    openapi["paths"].pop("/consult/ask")
    openapi_path = write_json(tmp_path, "openapi.json", openapi)

    errors = validator.validate_platform_contract(
        MANIFEST_PATH,
        openapi_path,
        run_live_smoke=False,
    )

    assert any("openapi missing operation for consult_ask" in error for error in errors)


def test_platform_contract_validator_rejects_public_error_without_error_code(tmp_path):
    validator = load_contract_module()
    openapi = json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))
    openapi["components"]["schemas"]["PublicError"]["properties"].pop("error_code")
    openapi_path = write_json(tmp_path, "openapi.json", openapi)

    errors = validator.validate_platform_contract(
        MANIFEST_PATH,
        openapi_path,
        run_live_smoke=False,
    )

    assert any("openapi PublicError schema missing field error_code" in error for error in errors)


def test_platform_contract_validator_rejects_public_error_enum_missing_documented_code(tmp_path):
    validator = load_contract_module()
    openapi = json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))
    enum_values = openapi["components"]["schemas"]["PublicError"]["properties"]["error_code"]["enum"]
    enum_values.remove("EXCEL_REQUIRED_COLUMNS_MISSING")
    openapi_path = write_json(tmp_path, "openapi.json", openapi)

    errors = validator.validate_platform_contract(
        MANIFEST_PATH,
        openapi_path,
        run_live_smoke=False,
    )

    assert any(
        "openapi PublicError.error_code enum missing docs/ERROR_CODES.md codes: EXCEL_REQUIRED_COLUMNS_MISSING"
        in error
        for error in errors
    )


def test_platform_contract_validator_rejects_localhost_openapi_server_default(tmp_path):
    validator = load_contract_module()
    openapi = json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))
    openapi["servers"][0]["variables"]["baseUrl"]["default"] = "http://127.0.0.1:8010"
    openapi_path = write_json(tmp_path, "openapi.json", openapi)

    errors = validator.validate_platform_contract(
        MANIFEST_PATH,
        openapi_path,
        run_live_smoke=False,
    )

    assert any("openapi server baseUrl.default must be an HTTPS URL" in error for error in errors)
    assert any("openapi server baseUrl.default must not point to localhost" in error for error in errors)


def test_platform_contract_validator_rejects_manifest_path_missing_from_live_app(tmp_path):
    validator = load_contract_module()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    for plugin in manifest["plugins"]:
        if plugin["id"] == "notice_generate":
            plugin["path"] = "/notice/missing"
    manifest_path = write_json(tmp_path, "plugin_manifest.json", manifest)

    errors = validator.validate_platform_contract(
        manifest_path,
        OPENAPI_PATH,
        run_live_smoke=False,
    )

    assert any("FastAPI app missing live route for notice_generate" in error for error in errors)
