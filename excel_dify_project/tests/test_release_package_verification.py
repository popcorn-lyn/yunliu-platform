from __future__ import annotations

import importlib.util
import json
import hashlib
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest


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


def write_minimal_release_zip(
    tmp_path: Path,
    metadata: dict,
    extra_entries: dict[str, bytes | str] | None = None,
) -> Path:
    release_zip = tmp_path / "minimal-release.zip"
    root = "zhifutong-platform-agent/"
    with zipfile.ZipFile(release_zip, "w") as archive:
        archive.writestr(root + "README.md", "hello")
        for name, content in (extra_entries or {}).items():
            archive.writestr(root + name, content)
        archive.writestr(root + "RELEASE_CONTENTS.json", json.dumps(metadata, ensure_ascii=False, indent=2))
    return release_zip


def minimal_metadata(**overrides) -> dict:
    data = {
        "schema_version": "zhifutong.release_contents.v1",
        "package_name": "zhifutong-platform-agent",
        "version": "2026.06",
        "package_root": "zhifutong-platform-agent",
        "git_commit": "abc1234",
        "generated_at": "2026-06-20T20:00:00+00:00",
        "file_count": 1,
        "files": [
            {
                "path": "README.md",
                "sha256": "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824",
            }
        ],
        "platform_evidence_included": False,
        "platform_evidence_files": [],
        "platform_evidence_file_hashes": [],
        "remote_smoke_included": False,
        "remote_smoke_file": "",
        "remote_smoke_sha256": "",
    }
    data.update(overrides)
    return data


def test_release_package_verification_accepts_generated_package(tmp_path):
    verifier = load_verify_module()
    release_zip = build_test_release(tmp_path)

    assert verifier.verify_release_package(release_zip) == []


def test_release_package_verification_accepts_generated_package_with_manifest(tmp_path):
    verifier = load_verify_module()
    release_zip = build_test_release(tmp_path)

    assert verifier.verify_release_package(release_zip, MANIFEST_PATH) == []


def test_release_package_verification_cli_accepts_generated_package(tmp_path):
    release_zip = build_test_release(tmp_path)

    result = subprocess.run(
        [sys.executable, str(VERIFY_SCRIPT_PATH), str(release_zip), "--manifest", str(MANIFEST_PATH)],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Release package verification passed" in result.stdout


def test_release_package_verification_rejects_manifest_mismatch(tmp_path):
    verifier = load_verify_module()
    release_zip = write_minimal_release_zip(tmp_path, minimal_metadata())

    findings = verifier.verify_release_package(release_zip, MANIFEST_PATH)

    rendered = "\n".join(finding.message for finding in findings)
    assert "RELEASE_CONTENTS.files missing release manifest paths" in rendered
    assert "RELEASE_CONTENTS.files contains paths outside release manifest" in rendered


def test_release_package_verification_rejects_manifest_source_hash_mismatch(tmp_path):
    verifier = load_verify_module()
    release = load_release_module()
    manifest = release.load_manifest(MANIFEST_PATH)
    files = release.select_release_files(release.git_tracked_files(), manifest)
    output_path = tmp_path / "release.zip"
    release.build_release_zip(manifest, files, output_path)

    with zipfile.ZipFile(output_path, "r") as archive:
        root = f"{manifest['package_name']}/"
        metadata = json.loads(archive.read(root + "RELEASE_CONTENTS.json").decode("utf-8"))
    metadata["files"][0]["sha256"] = "0" * 64
    tampered_zip = tmp_path / "release-tampered-metadata.zip"
    with zipfile.ZipFile(output_path, "r") as source, zipfile.ZipFile(tampered_zip, "w") as target:
        for info in source.infolist():
            if info.filename.endswith("RELEASE_CONTENTS.json"):
                target.writestr(info.filename, json.dumps(metadata, ensure_ascii=False, indent=2))
            else:
                target.writestr(info, source.read(info.filename))

    findings = verifier.verify_release_package(tampered_zip, MANIFEST_PATH)

    assert any(
        "sha256 must match current release manifest source file" in finding.message
        for finding in findings
    )


def test_release_package_verification_rejects_extra_zip_entries(tmp_path):
    verifier = load_verify_module()
    release_zip = build_test_release(tmp_path)
    with zipfile.ZipFile(release_zip, "a") as archive:
        archive.writestr("zhifutong-platform-agent/extra.txt", "unexpected")

    findings = verifier.verify_release_package(release_zip)

    assert any(finding.source.endswith("extra.txt") and "not declared" in finding.message for finding in findings)


def test_release_package_verification_rejects_directory_zip_entries(tmp_path):
    verifier = load_verify_module()
    release_zip = write_minimal_release_zip(tmp_path, minimal_metadata())
    with zipfile.ZipFile(release_zip, "a") as archive:
        archive.writestr("zhifutong-platform-agent/empty/", "")

    findings = verifier.verify_release_package(release_zip)

    assert any(
        finding.source.endswith("empty/") and "directory entries" in finding.message
        for finding in findings
    )


def test_release_package_verification_rejects_encrypted_zip_entries():
    verifier = load_verify_module()
    info = zipfile.ZipInfo("zhifutong-platform-agent/README.md")
    info.flag_bits = verifier.ZIP_ENCRYPTED_FLAG

    errors = verifier.release_entry_metadata_errors(info)

    assert "release entry must not be encrypted" in errors


def test_release_package_verification_rejects_duplicate_zip_entries(tmp_path):
    verifier = load_verify_module()
    release_zip = write_minimal_release_zip(tmp_path, minimal_metadata())
    with zipfile.ZipFile(release_zip, "a") as archive:
        with pytest.warns(UserWarning, match="Duplicate name"):
            archive.writestr("zhifutong-platform-agent/README.md", "shadow copy")

    findings = verifier.verify_release_package(release_zip)

    assert any(
        finding.source.endswith("README.md") and "duplicate entry path" in finding.message
        for finding in findings
    )


def test_release_package_verification_rejects_symlink_zip_entries(tmp_path):
    verifier = load_verify_module()
    root = "zhifutong-platform-agent/"
    target = b"../escape"
    release_zip = tmp_path / "symlink-release.zip"
    metadata = minimal_metadata(
        files=[
            {
                "path": "README.md",
                "sha256": hashlib.sha256(target).hexdigest(),
            }
        ]
    )
    symlink_info = zipfile.ZipInfo(root + "README.md")
    symlink_info.external_attr = (stat.S_IFLNK | 0o777) << 16

    with zipfile.ZipFile(release_zip, "w") as archive:
        archive.writestr(symlink_info, target)
        archive.writestr(root + "RELEASE_CONTENTS.json", json.dumps(metadata, ensure_ascii=False, indent=2))

    findings = verifier.verify_release_package(release_zip)

    assert any(
        finding.source.endswith("README.md") and "not a symlink" in finding.message
        for finding in findings
    )


def test_release_package_verification_rejects_non_regular_zip_entries(tmp_path):
    verifier = load_verify_module()
    root = "zhifutong-platform-agent/"
    payload = b"pipe placeholder"
    release_zip = tmp_path / "fifo-release.zip"
    metadata = minimal_metadata(
        files=[
            {
                "path": "README.md",
                "sha256": hashlib.sha256(payload).hexdigest(),
            }
        ]
    )
    fifo_info = zipfile.ZipInfo(root + "README.md")
    fifo_info.external_attr = (stat.S_IFIFO | 0o644) << 16

    with zipfile.ZipFile(release_zip, "w") as archive:
        archive.writestr(fifo_info, payload)
        archive.writestr(root + "RELEASE_CONTENTS.json", json.dumps(metadata, ensure_ascii=False, indent=2))

    findings = verifier.verify_release_package(release_zip)

    assert any(
        finding.source.endswith("README.md") and "regular file" in finding.message
        for finding in findings
    )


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


def test_release_package_verification_rejects_invalid_release_file_sha(tmp_path):
    verifier = load_verify_module()
    release_zip = write_minimal_release_zip(
        tmp_path,
        minimal_metadata(files=[{"path": "README.md", "sha256": "not-a-sha"}]),
    )

    findings = verifier.verify_release_package(release_zip)

    assert any("RELEASE_CONTENTS.files[0].sha256 must be a 64-character lowercase hex sha256" in finding.message for finding in findings)


def test_release_package_verification_rejects_file_count_mismatch(tmp_path):
    verifier = load_verify_module()
    release_zip = write_minimal_release_zip(tmp_path, minimal_metadata(file_count=2))

    findings = verifier.verify_release_package(release_zip)

    assert any("file_count must match" in finding.message for finding in findings)


def test_release_package_verification_rejects_invalid_git_commit(tmp_path):
    verifier = load_verify_module()
    release_zip = write_minimal_release_zip(tmp_path, minimal_metadata(git_commit="not-a-sha"))

    findings = verifier.verify_release_package(release_zip)

    assert any("git_commit must be" in finding.message for finding in findings)


def test_release_package_verification_rejects_invalid_package_name(tmp_path):
    verifier = load_verify_module()
    release_zip = write_minimal_release_zip(
        tmp_path,
        minimal_metadata(package_name="../unsafe"),
    )

    findings = verifier.verify_release_package(release_zip)

    assert any("package_name must be a safe package identifier" in finding.message for finding in findings)


def test_release_package_verification_rejects_package_root_mismatch(tmp_path):
    verifier = load_verify_module()
    metadata = minimal_metadata(package_name="different-package")
    release_zip = write_minimal_release_zip(tmp_path, metadata)

    findings = verifier.verify_release_package(release_zip)

    assert any("package_root must match package_name" in finding.message for finding in findings)


def test_release_package_verification_rejects_invalid_version(tmp_path):
    verifier = load_verify_module()
    release_zip = write_minimal_release_zip(
        tmp_path,
        minimal_metadata(version="../2026.06"),
    )

    findings = verifier.verify_release_package(release_zip)

    assert any("version must be a non-empty safe version string" in finding.message for finding in findings)


def test_release_package_verification_rejects_missing_generated_at(tmp_path):
    verifier = load_verify_module()
    metadata = minimal_metadata()
    metadata.pop("generated_at")
    release_zip = write_minimal_release_zip(tmp_path, metadata)

    findings = verifier.verify_release_package(release_zip)

    assert any("generated_at must be an ISO timestamp with timezone" in finding.message for finding in findings)


def test_release_package_verification_rejects_generated_at_without_timezone(tmp_path):
    verifier = load_verify_module()
    release_zip = write_minimal_release_zip(
        tmp_path,
        minimal_metadata(generated_at="2026-06-20T20:00:00"),
    )

    findings = verifier.verify_release_package(release_zip)

    assert any("generated_at must include timezone" in finding.message for finding in findings)


def test_release_package_verification_rejects_future_generated_at(tmp_path):
    verifier = load_verify_module()
    release_zip = write_minimal_release_zip(
        tmp_path,
        minimal_metadata(generated_at="2999-01-01T00:00:00+00:00"),
    )

    findings = verifier.verify_release_package(release_zip)

    assert any("generated_at must not be in the future" in finding.message for finding in findings)


def test_release_package_verification_rejects_unsafe_release_file_path(tmp_path):
    verifier = load_verify_module()
    release_zip = write_minimal_release_zip(
        tmp_path,
        minimal_metadata(
            files=[
                {
                    "path": "../README.md",
                    "sha256": "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824",
                }
            ]
        ),
    )

    findings = verifier.verify_release_package(release_zip)

    assert any("RELEASE_CONTENTS.files[0].path must be a safe relative path" in finding.message for finding in findings)


def test_release_package_verification_rejects_evidence_metadata_mismatch(tmp_path):
    verifier = load_verify_module()
    metadata = minimal_metadata(
        platform_evidence_included=True,
        platform_evidence_files=["evidence.json"],
        platform_evidence_file_hashes=[
            {
                "path": "screenshots/01_agent_home.png",
                "sha256": "3a6eb0790f39ac87c94f3856b2dd2c5d110e6811602261a9a923d3bb23adc8b7",
            }
        ],
    )
    release_zip = write_minimal_release_zip(
        tmp_path,
        metadata,
        {"platform_evidence/screenshots/01_agent_home.png": b"data"},
    )

    findings = verifier.verify_release_package(release_zip)

    assert any("platform_evidence_files must match" in finding.message for finding in findings)


def test_release_package_verification_rejects_invalid_evidence_sha(tmp_path):
    verifier = load_verify_module()
    metadata = minimal_metadata(
        platform_evidence_included=True,
        platform_evidence_files=["evidence.json"],
        platform_evidence_file_hashes=[
            {
                "path": "evidence.json",
                "sha256": "A" * 64,
            }
        ],
    )
    release_zip = write_minimal_release_zip(tmp_path, metadata)

    findings = verifier.verify_release_package(release_zip)

    assert any(
        "platform_evidence_file_hashes[0].sha256 must be a 64-character lowercase hex sha256" in finding.message
        for finding in findings
    )


def test_release_package_verification_rejects_unsafe_evidence_path(tmp_path):
    verifier = load_verify_module()
    metadata = minimal_metadata(
        platform_evidence_included=True,
        platform_evidence_files=["../evidence.json"],
        platform_evidence_file_hashes=[
            {
                "path": "../evidence.json",
                "sha256": "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824",
            }
        ],
    )
    release_zip = write_minimal_release_zip(tmp_path, metadata)

    findings = verifier.verify_release_package(release_zip)

    assert any(
        "platform_evidence_file_hashes[0].path must be a safe relative path" in finding.message
        for finding in findings
    )


def test_release_package_verification_rejects_unsafe_evidence_listing_path(tmp_path):
    verifier = load_verify_module()
    metadata = minimal_metadata(
        platform_evidence_included=True,
        platform_evidence_files=["../evidence.json"],
        platform_evidence_file_hashes=[],
    )
    release_zip = write_minimal_release_zip(tmp_path, metadata)

    findings = verifier.verify_release_package(release_zip)

    assert any(
        "platform_evidence_files[0] must be a safe relative path" in finding.message
        for finding in findings
    )


def test_release_package_verification_rejects_remote_smoke_flag_mismatch(tmp_path):
    verifier = load_verify_module()
    release_zip = write_minimal_release_zip(tmp_path, minimal_metadata(remote_smoke_included=True))

    findings = verifier.verify_release_package(release_zip)

    assert any("remote_smoke_included must match" in finding.message for finding in findings)


def test_release_package_verification_rejects_remote_smoke_without_archived_evidence(tmp_path):
    verifier = load_verify_module()
    metadata = minimal_metadata(
        remote_smoke_included=True,
        remote_smoke_file="remote_smoke.json",
        remote_smoke_sha256="2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824",
    )
    release_zip = write_minimal_release_zip(
        tmp_path,
        metadata,
        {"platform_evidence/remote_smoke.json": b"hello"},
    )

    findings = verifier.verify_release_package(release_zip)

    assert any("platform_evidence_files must include reports/remote_smoke.json" in finding.message for finding in findings)


def test_release_package_verification_rejects_noncanonical_remote_smoke_file(tmp_path):
    verifier = load_verify_module()
    digest = "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
    metadata = minimal_metadata(
        platform_evidence_included=True,
        platform_evidence_files=["reports/remote_smoke.json"],
        platform_evidence_file_hashes=[{"path": "reports/remote_smoke.json", "sha256": digest}],
        remote_smoke_included=True,
        remote_smoke_file="reports/remote_smoke.json",
        remote_smoke_sha256=digest,
    )
    release_zip = write_minimal_release_zip(
        tmp_path,
        metadata,
        {"platform_evidence/reports/remote_smoke.json": b"hello"},
    )

    findings = verifier.verify_release_package(release_zip)

    assert any("remote_smoke_file must be remote_smoke.json" in finding.message for finding in findings)


def test_release_package_verification_rejects_remote_smoke_sha_mismatch(tmp_path):
    verifier = load_verify_module()
    archived_digest = "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
    remote_digest = "3a6eb0790f39ac87c94f3856b2dd2c5d110e6811602261a9a923d3bb23adc8b7"
    metadata = minimal_metadata(
        platform_evidence_included=True,
        platform_evidence_files=["reports/remote_smoke.json"],
        platform_evidence_file_hashes=[{"path": "reports/remote_smoke.json", "sha256": archived_digest}],
        remote_smoke_included=True,
        remote_smoke_file="remote_smoke.json",
        remote_smoke_sha256=remote_digest,
    )
    release_zip = write_minimal_release_zip(
        tmp_path,
        metadata,
        {
            "platform_evidence/reports/remote_smoke.json": b"hello",
            "platform_evidence/remote_smoke.json": b"data",
        },
    )

    findings = verifier.verify_release_package(release_zip)

    assert any(
        "remote_smoke_sha256 must match platform evidence reports/remote_smoke.json" in finding.message
        for finding in findings
    )


def test_release_package_verification_rejects_archived_remote_smoke_without_remote_metadata(tmp_path):
    verifier = load_verify_module()
    digest = "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
    metadata = minimal_metadata(
        platform_evidence_included=True,
        platform_evidence_files=["reports/remote_smoke.json"],
        platform_evidence_file_hashes=[{"path": "reports/remote_smoke.json", "sha256": digest}],
    )
    release_zip = write_minimal_release_zip(
        tmp_path,
        metadata,
        {"platform_evidence/reports/remote_smoke.json": b"hello"},
    )

    findings = verifier.verify_release_package(release_zip)

    assert any(
        "remote_smoke_included must be true when reports/remote_smoke.json is included" in finding.message
        for finding in findings
    )


def test_release_package_verification_rejects_unsafe_remote_smoke_path(tmp_path):
    verifier = load_verify_module()
    metadata = minimal_metadata(
        remote_smoke_included=True,
        remote_smoke_file="../remote_smoke.json",
        remote_smoke_sha256="2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824",
    )
    release_zip = write_minimal_release_zip(tmp_path, metadata)

    findings = verifier.verify_release_package(release_zip)

    assert any("remote_smoke_file must be a safe relative path" in finding.message for finding in findings)


def test_release_package_verification_rejects_invalid_remote_smoke_sha(tmp_path):
    verifier = load_verify_module()
    metadata = minimal_metadata(
        remote_smoke_included=True,
        remote_smoke_file="remote_smoke.json",
        remote_smoke_sha256="not-a-sha",
    )
    release_zip = write_minimal_release_zip(tmp_path, metadata)

    findings = verifier.verify_release_package(release_zip)

    assert any("remote_smoke_sha256 must be a 64-character lowercase hex sha256" in finding.message for finding in findings)


def test_release_package_verification_rejects_unsafe_archive_entry(tmp_path):
    verifier = load_verify_module()
    release_zip = write_minimal_release_zip(
        tmp_path,
        minimal_metadata(),
        {"../escape.txt": b"unexpected"},
    )

    findings = verifier.verify_release_package(release_zip)

    assert any(finding.source.endswith("../escape.txt") and "safe and relative" in finding.message for finding in findings)
