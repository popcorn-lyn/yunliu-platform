import importlib.util
import json
import subprocess
import sys
import zipfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
BUILD_SCRIPT_PATH = PROJECT_ROOT / "scripts" / "build_release_package.py"
VERIFY_SCRIPT_PATH = PROJECT_ROOT / "scripts" / "verify_release_package.py"
MANIFEST_PATH = REPO_ROOT / "docs" / "release_manifest.json"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def load_release_module():
    return load_module("build_release_package_for_verify_test", BUILD_SCRIPT_PATH)


def load_verify_module():
    return load_module("verify_release_package", VERIFY_SCRIPT_PATH)


def build_test_release(tmp_path: Path) -> Path:
    release = load_release_module()
    manifest = release.load_manifest(MANIFEST_PATH)
    files = release.select_release_files(release.git_tracked_files(), manifest)
    output_path = tmp_path / "release.zip"
    release.build_release_zip(manifest, files, output_path)
    return output_path


def test_release_package_verification_accepts_generated_package(tmp_path):
    verifier = load_verify_module()
    release_zip = build_test_release(tmp_path)

    assert verifier.verify_release_package(release_zip) == []


def test_release_package_verification_cli_accepts_generated_package(tmp_path):
    release_zip = build_test_release(tmp_path)

    result = subprocess.run(
        [sys.executable, str(VERIFY_SCRIPT_PATH), str(release_zip)],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Release package verification passed" in result.stdout


def test_release_package_verification_rejects_extra_zip_entries(tmp_path):
    verifier = load_verify_module()
    release_zip = build_test_release(tmp_path)
    with zipfile.ZipFile(release_zip, "a") as archive:
        archive.writestr("zhifutong-platform-agent/extra.txt", "unexpected")

    findings = verifier.verify_release_package(release_zip)

    assert any(finding.source.endswith("extra.txt") and "not declared" in finding.message for finding in findings)


def test_release_package_verification_rejects_hash_mismatch(tmp_path):
    verifier = load_verify_module()
    release_zip = tmp_path / "tampered.zip"
    root = "zhifutong-platform-agent/"
    metadata = {
        "schema_version": "zhifutong.release_contents.v1",
        "package_root": "zhifutong-platform-agent",
        "files": [{"path": "README.md", "sha256": "0" * 64}],
        "platform_evidence_file_hashes": [],
        "remote_smoke_file": "",
        "remote_smoke_sha256": "",
    }
    with zipfile.ZipFile(release_zip, "w") as archive:
        archive.writestr(root + "README.md", "hello")
        archive.writestr(root + "RELEASE_CONTENTS.json", json.dumps(metadata))

    findings = verifier.verify_release_package(release_zip)

    assert any(finding.source.endswith("README.md") and "sha256" in finding.message for finding in findings)
