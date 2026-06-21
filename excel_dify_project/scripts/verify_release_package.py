#!/usr/bin/env python3
"""Verify a Zhifutong release zip against its embedded RELEASE_CONTENTS manifest."""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import re
import stat
import subprocess
import sys
import zipfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


RELEASE_SCHEMA = "zhifutong.release_contents.v1"
METADATA_NAME = "RELEASE_CONTENTS.json"
ARCHIVED_REMOTE_SMOKE = "reports/remote_smoke.json"
REMOTE_SMOKE_FILE = "remote_smoke.json"
PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
DEFAULT_MANIFEST = REPO_ROOT / "docs" / "release_manifest.json"
GIT_COMMIT_PATTERN = re.compile(r"^[0-9a-f]{7,40}$")
PACKAGE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
VERSION_PATTERN = re.compile(r"^[0-9][0-9A-Za-z._-]{0,63}$")
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
FUTURE_TIMESTAMP_SKEW = timedelta(minutes=5)
ZIP_ENCRYPTED_FLAG = 0x1


@dataclass(frozen=True)
class Finding:
    source: str
    message: str


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_relative_zip_path(value: object, label: str) -> str:
    text = str(value or "").strip()
    parts = text.split("/")
    if (
        not text
        or text.startswith("/")
        or text.endswith("/")
        or "\\" in text
        or ":" in text
        or "//" in text
        or any(part in {"", ".", ".."} for part in parts)
    ):
        raise RuntimeError(f"{label} must be a safe relative path inside the release zip")
    return text


def safe_sha256_digest(value: object, label: str) -> str:
    digest = str(value or "").strip()
    if not SHA256_PATTERN.fullmatch(digest):
        raise RuntimeError(f"{label} must be a 64-character lowercase hex sha256")
    return digest


def is_safe_relative_zip_path(value: str) -> bool:
    try:
        safe_relative_zip_path(value, "release entry path")
    except RuntimeError:
        return False
    return True


def release_entry_type_error(info: zipfile.ZipInfo) -> str:
    unix_mode = info.external_attr >> 16
    file_type = stat.S_IFMT(unix_mode)
    if file_type == 0 or stat.S_ISREG(unix_mode):
        return ""
    if stat.S_ISLNK(unix_mode):
        return "release entry must be a regular file, not a symlink"
    return "release entry must be a regular file"


def release_entry_metadata_errors(info: zipfile.ZipInfo) -> list[str]:
    errors: list[str] = []
    if info.is_dir() or info.filename.endswith("/"):
        errors.append("release zip must not contain directory entries")
        return errors
    if info.flag_bits & ZIP_ENCRYPTED_FLAG:
        errors.append("release entry must not be encrypted")
    entry_type_error = release_entry_type_error(info)
    if entry_type_error:
        errors.append(entry_type_error)
    return errors


def release_metadata_entries(names: list[str]) -> list[str]:
    return [name for name in names if name.endswith("/" + METADATA_NAME)]


def load_metadata(archive: zipfile.ZipFile) -> tuple[str, dict[str, Any]]:
    names = archive.namelist()
    metadata_entries = release_metadata_entries(names)
    if len(metadata_entries) != 1:
        raise RuntimeError(f"release zip must contain exactly one {METADATA_NAME}")
    metadata_name = metadata_entries[0]
    try:
        metadata = json.loads(archive.read(metadata_name).decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{metadata_name} is invalid JSON: {exc}") from exc
    if not isinstance(metadata, dict):
        raise RuntimeError(f"{metadata_name} must be a JSON object")
    return metadata_name, metadata


def expected_file_hashes(metadata: dict[str, Any]) -> dict[str, str]:
    package_root = safe_relative_zip_path(
        metadata.get("package_root", ""),
        "RELEASE_CONTENTS.package_root",
    )
    root = package_root + "/"

    expected: dict[str, str] = {}
    files = metadata.get("files", [])
    if not isinstance(files, list) or not files:
        raise RuntimeError("RELEASE_CONTENTS.files must be a non-empty list")
    for index, item in enumerate(files):
        if not isinstance(item, dict):
            raise RuntimeError(f"RELEASE_CONTENTS.files[{index}] must be an object")
        path = safe_relative_zip_path(item.get("path", ""), f"RELEASE_CONTENTS.files[{index}].path")
        digest = str(item.get("sha256", "")).strip()
        if not digest:
            raise RuntimeError(f"RELEASE_CONTENTS.files[{index}] must include path and sha256")
        digest = safe_sha256_digest(digest, f"RELEASE_CONTENTS.files[{index}].sha256")
        expected[root + path] = digest

    evidence_hashes = metadata.get("platform_evidence_file_hashes", [])
    if evidence_hashes is None:
        evidence_hashes = []
    if not isinstance(evidence_hashes, list):
        raise RuntimeError("RELEASE_CONTENTS.platform_evidence_file_hashes must be a list")
    for index, item in enumerate(evidence_hashes):
        if not isinstance(item, dict):
            raise RuntimeError(f"RELEASE_CONTENTS.platform_evidence_file_hashes[{index}] must be an object")
        path = safe_relative_zip_path(
            item.get("path", ""),
            f"RELEASE_CONTENTS.platform_evidence_file_hashes[{index}].path",
        )
        digest = str(item.get("sha256", "")).strip()
        if not digest:
            raise RuntimeError(
                f"RELEASE_CONTENTS.platform_evidence_file_hashes[{index}] must include path and sha256"
            )
        digest = safe_sha256_digest(
            digest,
            f"RELEASE_CONTENTS.platform_evidence_file_hashes[{index}].sha256",
        )
        expected[root + "platform_evidence/" + path] = digest

    remote_smoke_file = str(metadata.get("remote_smoke_file", "")).strip()
    remote_smoke_digest = str(metadata.get("remote_smoke_sha256", "")).strip()
    if remote_smoke_file or remote_smoke_digest:
        if not remote_smoke_file or not remote_smoke_digest:
            raise RuntimeError("remote smoke metadata must include both remote_smoke_file and remote_smoke_sha256")
        remote_smoke_file = safe_relative_zip_path(
            remote_smoke_file,
            "RELEASE_CONTENTS.remote_smoke_file",
        )
        remote_smoke_digest = safe_sha256_digest(
            remote_smoke_digest,
            "RELEASE_CONTENTS.remote_smoke_sha256",
        )
        expected[root + "platform_evidence/" + remote_smoke_file] = remote_smoke_digest

    return expected


def duplicate_values(values: list[str]) -> list[str]:
    seen: set[str] = set()
    duplicates: set[str] = set()
    for value in values:
        if value in seen:
            duplicates.add(value)
        seen.add(value)
    return sorted(duplicates)


def run_git(args: list[str], repo_root: Path = REPO_ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=repo_root,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def git_tracked_files(repo_root: Path = REPO_ROOT) -> list[str]:
    result = run_git(["ls-files", "-z"], repo_root)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip())
    return [item for item in result.stdout.split("\0") if item]


def has_any_prefix(path: str, prefixes: list[str]) -> bool:
    return any(path.startswith(prefix) for prefix in prefixes)


def matches_any_glob(path: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatchcase(path, pattern) for pattern in patterns)


def select_manifest_files(tracked_files: list[str], manifest: dict[str, Any]) -> list[str]:
    include_paths = set(manifest.get("include_paths", []))
    include_prefixes = list(manifest.get("include_prefixes", []))
    include_globs = list(manifest.get("include_globs", []))
    exclude_paths = set(manifest.get("exclude_paths", []))
    exclude_prefixes = list(manifest.get("exclude_prefixes", []))
    exclude_globs = list(manifest.get("exclude_globs", []))

    selected: list[str] = []
    tracked_set = set(tracked_files)
    for path in tracked_files:
        included = (
            path in include_paths
            or has_any_prefix(path, include_prefixes)
            or matches_any_glob(path, include_globs)
        )
        excluded = (
            path in exclude_paths
            or has_any_prefix(path, exclude_prefixes)
            or matches_any_glob(path, exclude_globs)
        )
        if included and not excluded:
            selected.append(path)

    missing_explicit = sorted(path for path in include_paths if path not in tracked_set)
    if missing_explicit:
        raise RuntimeError(
            "release manifest references missing tracked files: "
            + ", ".join(missing_explicit)
        )
    return sorted(dict.fromkeys(selected))


def metadata_file_hashes(metadata: dict[str, Any]) -> dict[str, str]:
    files = metadata.get("files", [])
    if not isinstance(files, list):
        return {}
    result: dict[str, str] = {}
    for item in files:
        if not isinstance(item, dict):
            continue
        path = str(item.get("path", "")).strip()
        digest = str(item.get("sha256", "")).strip()
        if path and digest:
            result[path] = digest
    return result


def manifest_match_findings(
    metadata_name: str,
    metadata: dict[str, Any],
    manifest_path: Path,
    repo_root: Path = REPO_ROOT,
) -> list[Finding]:
    findings: list[Finding] = []
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        expected_paths = select_manifest_files(git_tracked_files(repo_root), manifest)
    except Exception as exc:
        return [Finding(str(manifest_path), f"release manifest match check failed: {exc}")]

    if metadata.get("package_name") != manifest.get("package_name"):
        findings.append(Finding(metadata_name, "package_name must match release manifest"))
    if metadata.get("version") != manifest.get("version"):
        findings.append(Finding(metadata_name, "version must match release manifest"))

    metadata_hashes = metadata_file_hashes(metadata)
    metadata_paths = sorted(metadata_hashes)
    missing = sorted(set(expected_paths) - set(metadata_paths))
    unexpected = sorted(set(metadata_paths) - set(expected_paths))
    if missing:
        findings.append(
            Finding(
                metadata_name,
                "RELEASE_CONTENTS.files missing release manifest paths: "
                + ", ".join(missing[:20]),
            )
        )
    if unexpected:
        findings.append(
            Finding(
                metadata_name,
                "RELEASE_CONTENTS.files contains paths outside release manifest: "
                + ", ".join(unexpected[:20]),
            )
        )

    for path in expected_paths:
        if path not in metadata_hashes:
            continue
        repo_file = repo_root / path
        try:
            expected_digest = file_sha256(repo_file)
        except OSError as exc:
            findings.append(Finding(path, f"release manifest source file cannot be hashed: {exc}"))
            continue
        if metadata_hashes[path] != expected_digest:
            findings.append(Finding(path, "RELEASE_CONTENTS sha256 must match current release manifest source file"))
    return findings


def release_generated_at_findings(metadata_name: str, value: Any) -> list[Finding]:
    if not isinstance(value, str) or not value.strip():
        return [Finding(metadata_name, "generated_at must be an ISO timestamp with timezone")]
    try:
        generated_at = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return [Finding(metadata_name, "generated_at must be an ISO timestamp with timezone")]
    if generated_at.tzinfo is None or generated_at.utcoffset() is None:
        return [Finding(metadata_name, "generated_at must include timezone")]
    if generated_at > datetime.now(timezone.utc) + FUTURE_TIMESTAMP_SKEW:
        return [Finding(metadata_name, "generated_at must not be in the future")]
    return []


def release_identity_findings(metadata_name: str, metadata: dict[str, Any]) -> list[Finding]:
    findings: list[Finding] = []
    package_name = str(metadata.get("package_name", "")).strip()
    version = str(metadata.get("version", "")).strip()
    if not PACKAGE_NAME_PATTERN.fullmatch(package_name):
        findings.append(Finding(metadata_name, "package_name must be a safe package identifier"))
    try:
        package_root = safe_relative_zip_path(metadata.get("package_root", ""), "RELEASE_CONTENTS.package_root")
    except RuntimeError:
        package_root = ""
    if package_name and package_root and package_root != package_name:
        findings.append(Finding(metadata_name, "package_root must match package_name"))
    if not VERSION_PATTERN.fullmatch(version):
        findings.append(Finding(metadata_name, "version must be a non-empty safe version string"))
    return findings


def metadata_consistency_findings(metadata_name: str, metadata: dict[str, Any]) -> list[Finding]:
    findings: list[Finding] = []
    findings.extend(release_identity_findings(metadata_name, metadata))
    git_commit = str(metadata.get("git_commit", "")).strip()
    if not GIT_COMMIT_PATTERN.fullmatch(git_commit):
        findings.append(Finding(metadata_name, "git_commit must be a 7..40 character lowercase hex commit"))
    findings.extend(release_generated_at_findings(metadata_name, metadata.get("generated_at")))

    files = metadata.get("files", [])
    if isinstance(files, list):
        file_paths = [str(item.get("path", "")).strip() for item in files if isinstance(item, dict)]
        if metadata.get("file_count") != len(files):
            findings.append(Finding(metadata_name, "file_count must match RELEASE_CONTENTS.files length"))
        duplicate_file_paths = duplicate_values([path for path in file_paths if path])
        if duplicate_file_paths:
            findings.append(
                Finding(
                    metadata_name,
                    "RELEASE_CONTENTS.files contains duplicate paths: " + ", ".join(duplicate_file_paths),
                )
            )

    evidence_files = metadata.get("platform_evidence_files", [])
    if evidence_files is None:
        evidence_files = []
    evidence_hashes = metadata.get("platform_evidence_file_hashes", [])
    if evidence_hashes is None:
        evidence_hashes = []

    if not isinstance(evidence_files, list):
        findings.append(Finding(metadata_name, "platform_evidence_files must be a list"))
        evidence_paths: list[str] = []
    else:
        evidence_paths = [str(path).strip() for path in evidence_files]
        for index, path in enumerate(evidence_paths):
            try:
                safe_relative_zip_path(path, f"RELEASE_CONTENTS.platform_evidence_files[{index}]")
            except RuntimeError as exc:
                findings.append(Finding(metadata_name, str(exc)))
        duplicate_evidence_paths = duplicate_values([path for path in evidence_paths if path])
        if duplicate_evidence_paths:
            findings.append(
                Finding(
                    metadata_name,
                    "platform_evidence_files contains duplicate paths: " + ", ".join(duplicate_evidence_paths),
                )
            )

    if isinstance(evidence_hashes, list):
        evidence_hash_paths = [
            str(item.get("path", "")).strip()
            for item in evidence_hashes
            if isinstance(item, dict)
        ]
        evidence_hash_by_path = {
            str(item.get("path", "")).strip(): str(item.get("sha256", "")).strip()
            for item in evidence_hashes
            if isinstance(item, dict)
        }
        duplicate_evidence_hash_paths = duplicate_values([path for path in evidence_hash_paths if path])
        if duplicate_evidence_hash_paths:
            findings.append(
                Finding(
                    metadata_name,
                    "platform_evidence_file_hashes contains duplicate paths: "
                    + ", ".join(duplicate_evidence_hash_paths),
                )
            )
        if evidence_paths != evidence_hash_paths:
            findings.append(
                Finding(metadata_name, "platform_evidence_files must match platform_evidence_file_hashes paths")
            )
    else:
        evidence_hash_paths = []
        evidence_hash_by_path = {}

    evidence_included = metadata.get("platform_evidence_included")
    if evidence_included is not bool(evidence_paths):
        findings.append(
            Finding(metadata_name, "platform_evidence_included must match platform evidence file metadata")
        )

    remote_smoke_file = str(metadata.get("remote_smoke_file", "")).strip()
    remote_smoke_digest = str(metadata.get("remote_smoke_sha256", "")).strip()
    remote_smoke_included = metadata.get("remote_smoke_included")
    if remote_smoke_included is not bool(remote_smoke_file and remote_smoke_digest):
        findings.append(Finding(metadata_name, "remote_smoke_included must match remote smoke metadata"))
    if ARCHIVED_REMOTE_SMOKE in evidence_paths and remote_smoke_included is not True:
        findings.append(Finding(metadata_name, f"remote_smoke_included must be true when {ARCHIVED_REMOTE_SMOKE} is included"))
    if remote_smoke_included is True:
        if remote_smoke_file != REMOTE_SMOKE_FILE:
            findings.append(Finding(metadata_name, f"remote_smoke_file must be {REMOTE_SMOKE_FILE}"))
        if ARCHIVED_REMOTE_SMOKE not in evidence_paths:
            findings.append(Finding(metadata_name, f"platform_evidence_files must include {ARCHIVED_REMOTE_SMOKE}"))
        archived_digest = evidence_hash_by_path.get(ARCHIVED_REMOTE_SMOKE, "")
        if archived_digest and remote_smoke_digest and remote_smoke_digest != archived_digest:
            findings.append(Finding(metadata_name, f"remote_smoke_sha256 must match platform evidence {ARCHIVED_REMOTE_SMOKE}"))

    return findings


def verify_release_package(path: Path, manifest_path: Path | None = None) -> list[Finding]:
    findings: list[Finding] = []
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        return [Finding(str(path), f"invalid zip file: {exc}")]

    with archive:
        try:
            metadata_name, metadata = load_metadata(archive)
            expected = expected_file_hashes(metadata)
        except RuntimeError as exc:
            return [Finding(str(path), str(exc))]

        if metadata.get("schema_version") != RELEASE_SCHEMA:
            findings.append(
                Finding(metadata_name, f"schema_version must be {RELEASE_SCHEMA}")
            )
        findings.extend(metadata_consistency_findings(metadata_name, metadata))
        if manifest_path:
            findings.extend(manifest_match_findings(metadata_name, metadata, manifest_path))

        package_root = safe_relative_zip_path(
            metadata.get("package_root", ""),
            "RELEASE_CONTENTS.package_root",
        )
        expected_metadata_name = package_root + "/" + METADATA_NAME
        if metadata_name != expected_metadata_name:
            findings.append(
                Finding(metadata_name, f"metadata path must be {expected_metadata_name}")
            )

        archive_infos = archive.infolist()
        for info in archive_infos:
            for entry_error in release_entry_metadata_errors(info):
                findings.append(Finding(info.filename, entry_error))

        archive_entries = [info for info in archive_infos if not info.is_dir() and not info.filename.endswith("/")]
        archive_entry_names = [info.filename for info in archive_entries]
        duplicate_archive_names = duplicate_values(archive_entry_names)
        for name in duplicate_archive_names:
            findings.append(Finding(name, "release zip contains duplicate entry path"))

        archive_names = set(archive_entry_names)
        for name in sorted(archive_names):
            if not is_safe_relative_zip_path(name):
                findings.append(Finding(name, "release entry path must be safe and relative"))
        expected_names = set(expected) | {metadata_name}
        missing = sorted(expected_names - archive_names)
        extra = sorted(archive_names - expected_names)
        for name in missing:
            findings.append(Finding(name, "expected release entry is missing"))
        for name in extra:
            findings.append(Finding(name, "release entry is not declared in RELEASE_CONTENTS"))

        for name, expected_digest in sorted(expected.items()):
            if name not in archive_names:
                continue
            actual_digest = sha256_bytes(archive.read(name))
            if actual_digest != expected_digest:
                findings.append(Finding(name, "sha256 does not match RELEASE_CONTENTS"))

    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify a Zhifutong release zip integrity manifest.")
    parser.add_argument("release_zip", type=Path)
    parser.add_argument(
        "--manifest",
        type=Path,
        default=None,
        help="Optional release_manifest.json. When provided, RELEASE_CONTENTS.files must match the current repo whitelist and sha256 values.",
    )
    args = parser.parse_args()

    findings = verify_release_package(args.release_zip, args.manifest)
    if findings:
        print("Release package verification failed:", file=sys.stderr)
        for finding in findings:
            print(f"- {finding.source}: {finding.message}", file=sys.stderr)
        return 1

    print(f"Release package verification passed: {args.release_zip}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
