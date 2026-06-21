import importlib.util
import subprocess
import sys
import zipfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "verify_final_artifacts.py"


def load_verify_module():
    spec = importlib.util.spec_from_file_location("verify_final_artifacts", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_final_artifact_scan_allows_placeholders(tmp_path):
    verify = load_verify_module()
    artifact = tmp_path / "safe.md"
    artifact.write_text(
        "\n".join(
            [
                "Authorization: Bearer <token>",
                "Authorization: Bearer ${ZHIFUTONG_API_TOKEN}",
                "GET /download?api_token=<token>",
                "ZHIFUTONG_API_TOKEN=replace-with-a-real-secret",
                "ZHIFUTONG_IDENTITY_CONTEXT_SECRET=${ZHIFUTONG_IDENTITY_CONTEXT_SECRET}",
                "ZHIFUTONG_LLM_API_KEY=${ZHIFUTONG_LLM_API_KEY}",
                "ZHIFUTONG_EMBED_API_KEY=<api-key>",
                "DIFY_API_KEY={{DIFY_API_KEY}}",
            ]
        ),
        encoding="utf-8",
    )

    assert verify.scan_artifacts([artifact]) == []


def test_final_artifact_scan_rejects_realistic_token_values(tmp_path):
    verify = load_verify_module()
    artifact = tmp_path / "leaky.json"
    leaky_url = "https://example.edu/download?api_token=" + "real-production-token-123456"
    artifact.write_text(
        '{"url": "' + leaky_url + '"}',
        encoding="utf-8",
    )

    findings = verify.scan_artifacts([artifact])

    assert len(findings) == 1
    assert "api_token query value" in findings[0].message


def test_final_artifact_scan_ignores_python_env_string_fixtures(tmp_path):
    verify = load_verify_module()
    artifact = tmp_path / "test_fixture.py"
    artifact.write_text(
        'broken_template = current_template_text().replace("ZHIFUTONG_API_TOKEN=\\n", "")\n',
        encoding="utf-8",
    )

    assert verify.scan_artifacts([artifact]) == []


def test_final_artifact_scan_rejects_llm_and_dify_key_assignments_without_leaking_values(tmp_path):
    verify = load_verify_module()
    artifact = tmp_path / "leaky.env"
    llm_key = "real-llm-key-1234567890"
    dify_key = "sk-" + "a" * 40
    artifact.write_text(
        "\n".join(
            [
                f"ZHIFUTONG_LLM_API_KEY={llm_key}",
                f"DIFY_API_KEY={dify_key}",
            ]
        ),
        encoding="utf-8",
    )

    findings = verify.scan_artifacts([artifact])
    rendered = "\n".join(f"{finding.source}: {finding.message}" for finding in findings)

    assert "possible ZHIFUTONG_LLM_API_KEY assignment leak" in rendered
    assert "possible DIFY_API_KEY assignment leak" in rendered
    assert "possible openai-style api key leak" in rendered
    assert llm_key not in rendered
    assert dify_key not in rendered


def test_final_artifact_scan_rejects_identity_secret_and_signature_without_leaking_values(tmp_path):
    verify = load_verify_module()
    artifact = tmp_path / "leaky_identity.md"
    identity_secret = "real-identity-context-secret-1234567890"
    signature = "sha256=" + "a" * 64
    artifact.write_text(
        "\n".join(
            [
                f"ZHIFUTONG_IDENTITY_CONTEXT_SECRET={identity_secret}",
                "X-Zhifutong-Identity-Signature: " + signature,
            ]
        ),
        encoding="utf-8",
    )

    findings = verify.scan_artifacts([artifact])
    rendered = "\n".join(f"{finding.source}: {finding.message}" for finding in findings)

    assert "possible ZHIFUTONG_IDENTITY_CONTEXT_SECRET assignment leak" in rendered
    assert "possible identity signature header leak" in rendered
    assert identity_secret not in rendered
    assert signature not in rendered


def test_final_artifact_scan_rejects_high_confidence_secret_in_zip(tmp_path):
    verify = load_verify_module()
    archive_path = tmp_path / "release.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("docs/leaky.md", "-----BEGIN " + "PRIVATE KEY-----\n")

    findings = verify.scan_artifacts([archive_path])

    assert len(findings) == 1
    assert "possible private key leak" in findings[0].message


def test_final_artifact_scan_reads_zip_members(tmp_path):
    verify = load_verify_module()
    archive_path = tmp_path / "release.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("docs/safe.md", "Authorization: Bearer <token>\n")
        archive.writestr("platform_evidence/remote_smoke.json", '{"base_url":"https://example.edu"}')

    assert verify.scan_artifacts([archive_path]) == []


def test_final_artifact_cli_fails_on_leak(tmp_path):
    artifact = tmp_path / "leaky.md"
    artifact.write_text(
        "https://example.edu/download?api_token=" + "real-production-token-123456",
        encoding="utf-8",
    )

    result = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), str(artifact)],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 1
    assert "possible api_token query value leak" in result.stderr


def test_final_artifact_cli_does_not_echo_secret_values(tmp_path):
    artifact = tmp_path / "leaky.md"
    secret = "sk-" + "b" * 40
    artifact.write_text(f"DIFY_API_KEY={secret}", encoding="utf-8")

    result = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), str(artifact)],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 1
    assert "possible DIFY_API_KEY assignment leak" in result.stderr
    assert secret not in result.stderr
