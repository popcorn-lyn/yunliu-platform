#!/usr/bin/env python3
"""Verify a Zhifutong release zip against its embedded RELEASE_CONTENTS manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any


RELEASE_SCHEMA = "zhifutong.release_contents.v1"
METADATA_NAME = "RELEASE_CONTENTS.json"


@dataclass(frozen=True)
class Finding:
    source: str
    message: str


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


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
    package_root = str(metadata.get("package_root", "")).strip().strip("/")
    if not package_root:
        raise RuntimeError("RELEASE_CONTENTS.package_root is required")
    root = package_root + "/"

    expected: dict[str, str] = {}
    files = metadata.get("files", [])
    if not isinstance(files, list) or not files:
        raise RuntimeError("RELEASE_CONTENTS.files must be a non-empty list")
    for index, item in enumerate(files):
        if not isinstance(item, dict):
            raise RuntimeError(f"RELEASE_CONTENTS.files[{index}] must be an object")
        path = str(item.get("path", "")).strip()
        digest = str(item.get("sha256", "")).strip()
        if not path or not digest:
            raise RuntimeError(f"RELEASE_CONTENTS.files[{index}] must include path and sha256")
        expected[root + path] = digest

    evidence_hashes = metadata.get("platform_evidence_file_hashes", [])
    if evidence_hashes is None:
        evidence_hashes = []
    if not isinstance(evidence_hashes, list):
        raise RuntimeError("RELEASE_CONTENTS.platform_evidence_file_hashes must be a list")
    for index, item in enumerate(evidence_hashes):
        if not isinstance(item, dict):
            raise RuntimeError(f"RELEASE_CONTENTS.platform_evidence_file_hashes[{index}] must be an object")
        path = str(item.get("path", "")).strip()
        digest = str(item.get("sha256", "")).strip()
        if not path or not digest:
            raise RuntimeError(
                f"RELEASE_CONTENTS.platform_evidence_file_hashes[{index}] must include path and sha256"
            )
        expected[root + "platform_evidence/" + path] = digest

    remote_smoke_file = str(metadata.get("remote_smoke_file", "")).strip()
    remote_smoke_digest = str(metadata.get("remote_smoke_sha256", "")).strip()
    if remote_smoke_file or remote_smoke_digest:
        if not remote_smoke_file or not remote_smoke_digest:
            raise RuntimeError("remote smoke metadata must include both remote_smoke_file and remote_smoke_sha256")
        expected[root + "platform_evidence/" + remote_smoke_file] = remote_smoke_digest

    return expected


def verify_release_package(path: Path) -> list[Finding]:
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

        package_root = str(metadata.get("package_root", "")).strip().strip("/")
        expected_metadata_name = package_root + "/" + METADATA_NAME
        if metadata_name != expected_metadata_name:
            findings.append(
                Finding(metadata_name, f"metadata path must be {expected_metadata_name}")
            )

        archive_names = {name for name in archive.namelist() if not name.endswith("/")}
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
    args = parser.parse_args()

    findings = verify_release_package(args.release_zip)
    if findings:
        print("Release package verification failed:", file=sys.stderr)
        for finding in findings:
            print(f"- {finding.source}: {finding.message}", file=sys.stderr)
        return 1

    print(f"Release package verification passed: {args.release_zip}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
