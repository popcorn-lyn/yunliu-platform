import importlib.util
import json
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "platform_readiness.py"
TEMPLATE_PATH = REPO_ROOT / "docs" / "platform" / "evidence_template.json"


def load_readiness_module():
    spec = importlib.util.spec_from_file_location("platform_readiness", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def section_by_id(report: dict, section_id: str) -> dict:
    return {section["id"]: section for section in report["sections"]}[section_id]


def complete_evidence(tmp_path: Path) -> Path:
    evidence_dir = tmp_path / "platform_evidence"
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
                path.write_bytes(b"redacted screenshot placeholder")

    evidence_path = evidence_dir / "evidence.json"
    evidence_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return evidence_path


def test_platform_readiness_report_marks_platform_evidence_pending():
    readiness = load_readiness_module()

    report = readiness.build_readiness_report()

    assert report["overall_status"] == "repo_ready_platform_pending"
    assert section_by_id(report, "delivery_materials")["status"] == "pass"
    assert section_by_id(report, "platform_assets")["status"] == "pass"
    assert section_by_id(report, "api_smoke")["status"] == "pass"
    assert section_by_id(report, "platform_evidence")["status"] == "manual_required"


def test_platform_readiness_requires_final_evidence_when_requested():
    readiness = load_readiness_module()

    report = readiness.build_readiness_report(require_evidence=True)

    assert report["overall_status"] == "failed"
    assert section_by_id(report, "platform_evidence")["status"] == "fail"


def test_platform_readiness_accepts_complete_evidence(tmp_path):
    readiness = load_readiness_module()
    evidence = complete_evidence(tmp_path)

    report = readiness.build_readiness_report(evidence=evidence)

    evidence_section = section_by_id(report, "platform_evidence")
    assert evidence_section["status"] == "pass"
    assert evidence_section["checks"][0]["details"]["evidence_file_count"] == 13
    assert report["overall_status"] in {"ready", "ready_with_warnings"}


def test_platform_readiness_cli_writes_json_report(tmp_path):
    report_path = tmp_path / "readiness.json"

    result = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--output", str(report_path)],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Platform readiness" in result.stdout
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["schema_version"] == "zhifutong.platform_readiness.v1"
    assert report["overall_status"] == "repo_ready_platform_pending"
