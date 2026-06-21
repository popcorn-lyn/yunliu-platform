import importlib.util
import json
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "validate_platform_evidence.py"
TEMPLATE_PATH = REPO_ROOT / "docs" / "platform" / "evidence_template.json"
FAKE_SCREENSHOT = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR"
    b"\x00\x00\x05\x00"
    b"\x00\x00\x02\xd0"
    b"\x08\x02\x00\x00\x00"
    b"\x00\x00\x00\x00"
    + b"\x00" * 2048
)
SMALL_SCREENSHOT = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR"
    b"\x00\x00\x01\x40"
    b"\x00\x00\x00\xb4"
    b"\x08\x02\x00\x00\x00"
    b"\x00\x00\x00\x00"
    + b"\x00" * 2048
)


def load_evidence_module():
    spec = importlib.util.spec_from_file_location("validate_platform_evidence", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def complete_evidence(tmp_path: Path) -> Path:
    evidence_dir = tmp_path / "platform_evidence"
    screenshot_dir = evidence_dir / "screenshots"
    screenshot_dir.mkdir(parents=True)

    data = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
    data["agent"].update(
        {
            "platform_app_id": "app-demo",
            "configured_by": "team",
            "configured_at": "2026-06-20T20:00:00+08:00",
            "repo_commit": "abc1234",
        }
    )
    data["security_confirmations"] = {
        key: True for key in data["security_confirmations"]
    }

    for section_name in ("configuration_evidence", "acceptance_cases"):
        for item in data[section_name]:
            item["status"] = "passed"
            item["notes"] = "已使用脱敏样例完成。"
            for relative_path in item["evidence_files"]:
                path = evidence_dir / relative_path
                path.parent.mkdir(parents=True, exist_ok=True)
                if relative_path.startswith("screenshots/"):
                    path.write_bytes(FAKE_SCREENSHOT)
                else:
                    path.write_text('{"status":"ready"}\n', encoding="utf-8")

    evidence_path = evidence_dir / "evidence.json"
    evidence_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return evidence_path


def test_platform_evidence_template_shape_allows_pending():
    result = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), str(TEMPLATE_PATH), "--allow-pending"],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Platform evidence validated" in result.stdout


def test_platform_evidence_template_is_not_final_evidence():
    result = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), str(TEMPLATE_PATH)],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 1
    assert "status must be passed" in result.stderr
    assert "security_confirmations.team_only_permissions must be true" in result.stderr


def test_complete_platform_evidence_passes_and_lists_files(tmp_path):
    evidence = complete_evidence(tmp_path)
    validator = load_evidence_module()

    data, evidence_files, errors = validator.validate_platform_evidence(evidence)

    assert errors == []
    assert data["agent"]["name"] == "智服通学生服务中心智能体"
    assert "screenshots/01_agent_home.png" in evidence_files
    assert "screenshots/14_sensitive_redaction.png" in evidence_files
    assert "reports/remote_smoke.json" in evidence_files


def test_platform_evidence_rejects_sensitive_notes(tmp_path):
    evidence = complete_evidence(tmp_path)
    data = json.loads(evidence.read_text(encoding="utf-8"))
    data["configuration_evidence"][0]["notes"] = (
        "临时 token Authorization: " + "Bearer " + "abcdefghijklmnopqrstuvwxyz"
    )
    evidence.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)

    assert any("bearer_token" in error for error in errors)


def test_platform_evidence_rejects_placeholder_screenshot(tmp_path):
    evidence = complete_evidence(tmp_path)
    screenshot = evidence.parent / "screenshots" / "01_agent_home.png"
    screenshot.write_bytes(b"redacted screenshot placeholder")

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)
    rendered = "\n".join(errors)

    assert "screenshots/01_agent_home.png" in rendered
    assert "too small" in rendered
    assert "placeholder" in rendered


def test_platform_evidence_rejects_low_resolution_screenshot(tmp_path):
    evidence = complete_evidence(tmp_path)
    screenshot = evidence.parent / "screenshots" / "01_agent_home.png"
    screenshot.write_bytes(SMALL_SCREENSHOT)

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)
    rendered = "\n".join(errors)

    assert "screenshots/01_agent_home.png" in rendered
    assert "resolution is too small" in rendered
    assert "320x180" in rendered


def test_platform_evidence_rejects_sensitive_referenced_text_file(tmp_path):
    evidence = complete_evidence(tmp_path)
    remote_report = evidence.parent / "reports" / "remote_smoke.json"
    sensitive_phone = "13800138000"
    remote_report.write_text(
        json.dumps({"notes": "截图里出现手机号 " + sensitive_phone}, ensure_ascii=False),
        encoding="utf-8",
    )

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)
    rendered = "\n".join(errors)

    assert "evidence file reports/remote_smoke.json contains sensitive-looking value: phone_number" in rendered
    assert sensitive_phone not in rendered


def test_platform_evidence_rejects_sensitive_evidence_path_without_echoing_value(tmp_path):
    evidence = complete_evidence(tmp_path)
    sensitive_phone = "13800138000"
    data = json.loads(evidence.read_text(encoding="utf-8"))
    data["configuration_evidence"][0]["evidence_files"] = [
        "screenshots/" + sensitive_phone + "-agent-home.png"
    ]
    evidence.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)
    rendered = "\n".join(errors)

    assert "contains sensitive-looking path: phone_number" in rendered
    assert sensitive_phone not in rendered
