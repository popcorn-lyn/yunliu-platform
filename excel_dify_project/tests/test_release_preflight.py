import importlib.util
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "preflight_release.py"


def load_preflight_module():
    spec = importlib.util.spec_from_file_location("preflight_release", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_release_preflight_script_passes_for_tracked_repository_files():
    result = subprocess.run(
        [sys.executable, str(SCRIPT_PATH)],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Release preflight passed" in result.stdout


def test_release_preflight_rejects_tracked_runtime_and_secret_paths():
    preflight = load_preflight_module()

    findings = preflight.find_forbidden_tracked_paths(
        [
            "excel_dify_project/.env",
            "excel_dify_project/.env.example",
            "excel_dify_project/logs/audit.log",
            "excel_dify_project/logs/.gitkeep",
            "excel_dify_project/outputs/result.xlsx",
            "excel_dify_project/outputs/.gitkeep",
            "excel_dify_project/policies/2026-policy.pdf",
            "excel_dify_project/data/consult_vectors.npz",
            "release/zhifutong-platform-agent.zip",
            "platform_evidence/screenshots/01_agent_home.png",
            "docs/PROJECT_BRIEF.md",
        ]
    )

    assert [finding.path for finding in findings] == [
        "excel_dify_project/.env",
        "excel_dify_project/logs/audit.log",
        "excel_dify_project/outputs/result.xlsx",
        "excel_dify_project/policies/2026-policy.pdf",
        "excel_dify_project/data/consult_vectors.npz",
        "release/zhifutong-platform-agent.zip",
        "platform_evidence/screenshots/01_agent_home.png",
    ]


def test_release_preflight_detects_high_confidence_secret_literals():
    preflight = load_preflight_module()

    findings = preflight.scan_text_for_secrets(
        "example.md",
        "\n".join(
            [
                "Authorization: Bearer <token>",
                "Authorization: Bearer ${ZHIFUTONG_API_TOKEN}",
                "Authorization: Bearer " + "real-production-token-1234567890",
                "-----BEGIN " + "PRIVATE KEY-----",
            ]
        ),
    )

    messages = [finding.message for finding in findings]
    assert "possible literal bearer token literal" in messages
    assert "possible private key literal" in messages
    assert len(findings) == 2
