import importlib.util
import json
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "validate_dependency_pins.py"


def load_pin_validator():
    spec = importlib.util.spec_from_file_location("validate_dependency_pins", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def write_frontend_files(tmp_path: Path, package_version: str = "1.2.3", lock_version: str = "1.2.3"):
    package_path = tmp_path / "package.json"
    lock_path = tmp_path / "package-lock.json"
    package_path.write_text(
        json.dumps({"dependencies": {"demo": package_version}, "devDependencies": {}}, indent=2),
        encoding="utf-8",
    )
    lock_path.write_text(
        json.dumps(
            {
                "packages": {
                    "": {"dependencies": {"demo": package_version}, "devDependencies": {}},
                    "node_modules/demo": {"version": lock_version},
                }
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return package_path, lock_path


def test_dependency_pin_validation_passes_current_files():
    validator = load_pin_validator()

    findings = validator.validate_dependency_pins()

    assert findings == []


def test_dependency_pin_validation_cli_passes_current_files():
    result = subprocess.run(
        [sys.executable, str(SCRIPT_PATH)],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Dependency pin validation passed" in result.stdout


def test_dependency_pin_validation_rejects_unpinned_python_requirement(tmp_path):
    validator = load_pin_validator()
    requirements = tmp_path / "requirements.txt"
    requirements.write_text("fastapi\nuvicorn==0.*\nhttpx==0.28.1\n", encoding="utf-8")
    package_path, lock_path = write_frontend_files(tmp_path)

    findings = validator.validate_dependency_pins((requirements,), package_path, lock_path)

    rendered = "\n".join(finding.format() for finding in findings)
    assert "fastapi" in rendered
    assert "uvicorn" in rendered
    assert "exact ==" in rendered


def test_dependency_pin_validation_rejects_frontend_range_and_lock_drift(tmp_path):
    validator = load_pin_validator()
    requirements = tmp_path / "requirements.txt"
    requirements.write_text("fastapi==0.128.8\n", encoding="utf-8")
    package_path, lock_path = write_frontend_files(tmp_path, package_version="^1.2.3", lock_version="1.2.4")

    findings = validator.validate_dependency_pins((requirements,), package_path, lock_path)
    rendered = "\n".join(finding.format() for finding in findings)

    assert "dependencies.demo must use an exact semver pin" in rendered
