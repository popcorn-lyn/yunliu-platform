#!/usr/bin/env python3
"""Validate a generated Zhifutong platform operator pack."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


DEFAULT_OPERATOR_PACK = Path("/tmp/zhifutong_platform_operator_pack")
MANIFEST_NAME = "OPERATOR_PACK_MANIFEST.json"
SCHEMA_VERSION = "zhifutong.platform_operator_pack.v1"


@dataclass(frozen=True)
class Finding:
    source: str
    message: str


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_manifest(operator_pack: Path) -> dict[str, Any]:
    manifest_path = operator_pack / MANIFEST_NAME
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise RuntimeError(f"{MANIFEST_NAME} is missing") from exc
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{MANIFEST_NAME} is invalid JSON: {exc}") from exc
    if not isinstance(manifest, dict):
        raise RuntimeError(f"{MANIFEST_NAME} must be a JSON object")
    return manifest


def manifest_expected_files(manifest: dict[str, Any]) -> set[str]:
    generated = manifest.get("generated_files", {})
    copied = manifest.get("copied_files", [])
    if not isinstance(generated, dict):
        raise RuntimeError("generated_files must be an object")
    if not isinstance(copied, list):
        raise RuntimeError("copied_files must be a list")
    expected = {str(path) for path in generated.values() if str(path).strip()}
    expected.update(str(path) for path in copied if str(path).strip())
    expected.add(MANIFEST_NAME)
    return expected


def manifest_hashes(manifest: dict[str, Any]) -> dict[str, str]:
    hashes = manifest.get("file_hashes", [])
    if not isinstance(hashes, list):
        raise RuntimeError("file_hashes must be a list")
    result: dict[str, str] = {}
    for index, item in enumerate(hashes):
        if not isinstance(item, dict):
            raise RuntimeError(f"file_hashes[{index}] must be an object")
        path = str(item.get("path", "")).strip()
        digest = str(item.get("sha256", "")).strip()
        if not path or not digest:
            raise RuntimeError(f"file_hashes[{index}] must include path and sha256")
        result[path] = digest
    return result


def actual_pack_files(operator_pack: Path) -> set[str]:
    return {
        str(path.relative_to(operator_pack))
        for path in operator_pack.rglob("*")
        if path.is_file()
    }


def validate_operator_pack(operator_pack: Path = DEFAULT_OPERATOR_PACK) -> list[Finding]:
    findings: list[Finding] = []
    if not operator_pack.is_dir():
        return [Finding(str(operator_pack), "operator pack directory is missing")]

    try:
        manifest = load_manifest(operator_pack)
        expected_files = manifest_expected_files(manifest)
        expected_hashes = manifest_hashes(manifest)
    except RuntimeError as exc:
        return [Finding(str(operator_pack / MANIFEST_NAME), str(exc))]

    if manifest.get("schema_version") != SCHEMA_VERSION:
        findings.append(Finding(MANIFEST_NAME, f"schema_version must be {SCHEMA_VERSION}"))
    if manifest.get("does_not_include_real_platform_screenshots") is not True:
        findings.append(Finding(MANIFEST_NAME, "does_not_include_real_platform_screenshots must be true"))

    actual_files = actual_pack_files(operator_pack)
    missing = sorted(expected_files - actual_files)
    extra = sorted(actual_files - expected_files)
    for relative_path in missing:
        findings.append(Finding(relative_path, "expected operator pack file is missing"))
    for relative_path in extra:
        findings.append(Finding(relative_path, "operator pack file is not declared in manifest"))

    for relative_path, expected_digest in sorted(expected_hashes.items()):
        file_path = operator_pack / relative_path
        if not file_path.is_file():
            continue
        actual_digest = file_sha256(file_path)
        if actual_digest != expected_digest:
            findings.append(Finding(relative_path, "sha256 does not match operator pack manifest"))

    unhashed = sorted((expected_files - {MANIFEST_NAME}) - set(expected_hashes))
    for relative_path in unhashed:
        findings.append(Finding(relative_path, "expected operator pack file is missing sha256 metadata"))

    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate a Zhifutong platform operator pack.")
    parser.add_argument("operator_pack", nargs="?", type=Path, default=DEFAULT_OPERATOR_PACK)
    args = parser.parse_args()

    findings = validate_operator_pack(args.operator_pack)
    if findings:
        print("Platform operator pack validation failed:", file=sys.stderr)
        for finding in findings:
            print(f"- {finding.source}: {finding.message}", file=sys.stderr)
        return 1

    print(f"Platform operator pack validation passed: {args.operator_pack}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
