import importlib.util
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "validate_env_template.py"
TEMPLATE_PATH = PROJECT_ROOT / ".env.example"


def load_template_validator():
    spec = importlib.util.spec_from_file_location("validate_env_template", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def write_template(tmp_path: Path, content: str) -> Path:
    template_path = tmp_path / ".env.example"
    template_path.write_text(content, encoding="utf-8")
    return template_path


def current_template_text() -> str:
    return TEMPLATE_PATH.read_text(encoding="utf-8")


def test_env_template_validation_passes_current_template():
    validator = load_template_validator()

    findings = validator.validate_template(TEMPLATE_PATH)

    assert findings == []


def test_env_template_validation_cli_passes_current_template():
    result = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--template", str(TEMPLATE_PATH)],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Environment template validation passed" in result.stdout


def test_env_template_validation_rejects_missing_required_key(tmp_path):
    validator = load_template_validator()
    broken_template = current_template_text().replace("ZHIFUTONG_API_TOKEN=\n", "")

    findings = validator.validate_template(write_template(tmp_path, broken_template))

    assert any(finding.key == "ZHIFUTONG_API_TOKEN" and "missing" in finding.message for finding in findings)


def test_env_template_validation_rejects_unsafe_defaults(tmp_path):
    validator = load_template_validator()
    broken_template = (
        current_template_text()
        .replace("ZHIFUTONG_ALLOWED_ORIGINS=http://127.0.0.1:8010,http://localhost:8010", "ZHIFUTONG_ALLOWED_ORIGINS=*")
        .replace("ZHIFUTONG_EXPORT_RAW_DETAIL=0", "ZHIFUTONG_EXPORT_RAW_DETAIL=1")
    )

    findings = validator.validate_template(write_template(tmp_path, broken_template))
    messages = [finding.format() for finding in findings]

    assert any("wildcard CORS origins" in message for message in messages)
    assert any("ZHIFUTONG_EXPORT_RAW_DETAIL" in message and "safe default must be 0" in message for message in messages)


def test_env_template_validation_rejects_real_looking_secret_without_leaking_value(tmp_path):
    validator = load_template_validator()
    secret = "real-production-token-1234567890"
    broken_template = current_template_text().replace("ZHIFUTONG_API_TOKEN=\n", f"ZHIFUTONG_API_TOKEN={secret}\n")

    findings = validator.validate_template(write_template(tmp_path, broken_template))
    rendered = "\n".join(finding.format() for finding in findings)

    assert "ZHIFUTONG_API_TOKEN" in rendered
    assert "non-placeholder value" in rendered
    assert secret not in rendered
