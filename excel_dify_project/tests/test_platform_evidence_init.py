import importlib.util
import json
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "init_platform_evidence.py"
VALIDATOR_PATH = PROJECT_ROOT / "scripts" / "validate_platform_evidence.py"


def load_init_module():
    spec = importlib.util.spec_from_file_location("init_platform_evidence", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_init_platform_evidence_creates_pending_scaffold(tmp_path):
    output = tmp_path / "platform_evidence" / "evidence.json"
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_PATH),
            "--output",
            str(output),
            "--repo-commit",
            "abc1234",
            "--platform-app-id",
            "app-demo",
            "--backend-base-url",
            "https://zhifutong-demo.dlut.edu.cn",
        ],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert output.is_file()
    assert (output.parent / "screenshots").is_dir()
    assert (output.parent / "reports").is_dir()
    assert (output.parent / "screenshot_manifest.md").is_file()
    assert not list((output.parent / "screenshots").glob("*.png"))

    data = json.loads(output.read_text(encoding="utf-8"))
    assert data["agent"]["repo_commit"] == "abc1234"
    assert data["agent"]["platform_app_id"] == "app-demo"
    assert data["agent"]["backend_base_url"] == "https://zhifutong-demo.dlut.edu.cn"
    assert data["configuration_evidence"][0]["status"] == "pending"

    manifest = (output.parent / "screenshot_manifest.md").read_text(encoding="utf-8")
    assert "screenshots/01_agent_home.png" in manifest
    assert "reports/remote_smoke.json" in manifest
    assert "agent.platform_app_id" in manifest
    assert "agent.backend_base_url" in manifest
    assert "不能是未来时间" in manifest
    assert "签名 header" in manifest
    assert "validate_platform_evidence.py" in manifest


def test_initialized_evidence_passes_pending_shape_validation(tmp_path):
    init = load_init_module()
    output = tmp_path / "platform_evidence" / "evidence.json"
    init.init_evidence_package(output, repo_commit="abc1234")

    result = subprocess.run(
        [sys.executable, str(VALIDATOR_PATH), str(output), "--allow-pending"],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Platform evidence validated" in result.stdout


def test_init_platform_evidence_refuses_to_overwrite_without_force(tmp_path):
    init = load_init_module()
    output = tmp_path / "platform_evidence" / "evidence.json"
    init.init_evidence_package(output, repo_commit="abc1234")

    try:
        init.init_evidence_package(output, repo_commit="def5678")
    except FileExistsError as exc:
        assert "--force" in str(exc)
    else:
        raise AssertionError("existing evidence.json must require --force")

    init.init_evidence_package(output, repo_commit="def5678", force=True)
    data = json.loads(output.read_text(encoding="utf-8"))
    assert data["agent"]["repo_commit"] == "def5678"


def test_init_platform_evidence_rejects_configured_at_without_timezone(tmp_path):
    init = load_init_module()
    output = tmp_path / "platform_evidence" / "evidence.json"

    try:
        init.init_evidence_package(
            output,
            configured_at="2026-06-20T20:00:00",
            repo_commit="abc1234",
        )
    except ValueError as exc:
        assert "configured_at must include a timezone offset" in str(exc)
    else:
        raise AssertionError("configured_at must include timezone when provided")

    assert not output.exists()


def test_init_platform_evidence_rejects_unsafe_backend_base_url(tmp_path):
    init = load_init_module()
    output = tmp_path / "platform_evidence" / "evidence.json"

    try:
        init.init_evidence_package(
            output,
            backend_base_url="https://user:secret@example.edu/api?token=secret",
            repo_commit="abc1234",
        )
    except ValueError as exc:
        assert "backend_base_url must not contain credentials" in str(exc)
    else:
        raise AssertionError("backend_base_url must be a clean HTTPS base URL")

    assert not output.exists()


def test_init_platform_evidence_rejects_placeholder_backend_base_url(tmp_path):
    init = load_init_module()
    output = tmp_path / "platform_evidence" / "evidence.json"

    try:
        init.init_evidence_package(
            output,
            backend_base_url="https://your-demo-domain.example",
            repo_commit="abc1234",
        )
    except ValueError as exc:
        assert "real backend URL, not a placeholder" in str(exc)
    else:
        raise AssertionError("backend_base_url must not be a placeholder")

    assert not output.exists()


def test_init_platform_evidence_rejects_localhost_backend_base_url(tmp_path):
    init = load_init_module()
    output = tmp_path / "platform_evidence" / "evidence.json"

    try:
        init.init_evidence_package(
            output,
            backend_base_url="https://127.0.0.1:8010",
            repo_commit="abc1234",
        )
    except ValueError as exc:
        assert "must not point to localhost or loopback addresses" in str(exc)
    else:
        raise AssertionError("backend_base_url must not be a localhost URL")

    assert not output.exists()


def test_init_platform_evidence_rejects_non_ascii_backend_placeholder(tmp_path):
    init = load_init_module()
    output = tmp_path / "platform_evidence" / "evidence.json"

    try:
        init.init_evidence_package(
            output,
            backend_base_url="https://\u771f\u5b9e\u540e\u7aef\u57df\u540d",
            repo_commit="abc1234",
        )
    except ValueError as exc:
        assert "real backend URL, not a placeholder" in str(exc)
    else:
        raise AssertionError("backend_base_url must not be a non-ASCII placeholder host")

    assert not output.exists()


def test_init_platform_evidence_rejects_future_configured_at(tmp_path):
    init = load_init_module()
    output = tmp_path / "platform_evidence" / "evidence.json"

    try:
        init.init_evidence_package(
            output,
            configured_at="2999-01-01T00:00:00+08:00",
            repo_commit="abc1234",
        )
    except ValueError as exc:
        assert "configured_at must not be in the future" in str(exc)
    else:
        raise AssertionError("configured_at must not be in the future")

    assert not output.exists()
