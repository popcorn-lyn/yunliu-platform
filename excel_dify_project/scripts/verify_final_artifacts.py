#!/usr/bin/env python3
"""Scan final Zhifutong artifacts for token leakage before submission."""

from __future__ import annotations

import argparse
import re
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


TEXT_SUFFIXES = {
    ".css",
    ".dockerignore",
    ".env.example",
    ".gitignore",
    ".html",
    ".ini",
    ".js",
    ".json",
    ".md",
    ".mjs",
    ".php",
    ".py",
    ".sh",
    ".toml",
    ".txt",
    ".vue",
    ".yaml",
    ".yml",
}

ALLOWED_TOKEN_VALUES = {
    "<token>",
    "${ZHIFUTONG_API_TOKEN}",
    "$ZHIFUTONG_API_TOKEN",
    "{{ZHIFUTONG_API_TOKEN}}",
    "expected-token",
    "wrong-token",
    "secret-token",
    "replace-with-a-real-secret",
}

BEARER_PATTERN = re.compile(r"Authorization\s*:\s*Bearer\s+(?P<value>[A-Za-z0-9._~+/=$\-\{\}<>]+)", re.IGNORECASE)
API_TOKEN_QUERY_PATTERN = re.compile(r"api_token=(?P<value>[^\s\"'<>`&]+)", re.IGNORECASE)
TOKEN_ASSIGNMENT_PATTERN = re.compile(r"ZHIFUTONG_API_TOKEN\s*=\s*(?P<value>[^\s\"'`]+)")


@dataclass(frozen=True)
class Finding:
    source: str
    message: str


def token_value_allowed(value: str) -> bool:
    stripped = value.strip().strip("\"'")
    if stripped in ALLOWED_TOKEN_VALUES:
        return True
    if stripped.startswith("${") or stripped.startswith("{{") or stripped.startswith("<"):
        return True
    if "{" in stripped or "}" in stripped:
        return True
    if stripped.startswith("(?"):
        return True
    return False


def should_scan_text(path: str) -> bool:
    return Path(path).suffix.lower() in TEXT_SUFFIXES or Path(path).name in {"Dockerfile"}


def scan_text(source: str, text: str) -> list[Finding]:
    findings: list[Finding] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        for label, pattern in (
            ("bearer token", BEARER_PATTERN),
            ("api_token query value", API_TOKEN_QUERY_PATTERN),
            ("api token assignment", TOKEN_ASSIGNMENT_PATTERN),
        ):
            for match in pattern.finditer(line):
                value = match.group("value")
                if not token_value_allowed(value):
                    findings.append(Finding(f"{source}:{line_number}", f"possible {label} leak"))
    return findings


def scan_plain_file(path: Path) -> list[Finding]:
    if not path.is_file():
        return [Finding(str(path), "artifact file is missing")]
    if not should_scan_text(path.name):
        return []
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return []
    return scan_text(str(path), text)


def scan_zip_file(path: Path) -> list[Finding]:
    findings: list[Finding] = []
    try:
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                if name.endswith("/") or not should_scan_text(name):
                    continue
                try:
                    text = archive.read(name).decode("utf-8")
                except UnicodeDecodeError:
                    continue
                findings.extend(scan_text(f"{path}!{name}", text))
    except zipfile.BadZipFile as exc:
        return [Finding(str(path), f"invalid zip file: {exc}")]
    return findings


def scan_artifacts(paths: Iterable[Path]) -> list[Finding]:
    findings: list[Finding] = []
    for path in paths:
        if path.suffix.lower() == ".zip":
            findings.extend(scan_zip_file(path))
        else:
            findings.extend(scan_plain_file(path))
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description="Scan final Zhifutong artifacts for token leakage.")
    parser.add_argument("artifacts", nargs="+", type=Path)
    args = parser.parse_args()

    findings = scan_artifacts(args.artifacts)
    if findings:
        print("Final artifact verification failed:", file=sys.stderr)
        for finding in findings:
            print(f"- {finding.source}: {finding.message}", file=sys.stderr)
        return 1

    print(f"Final artifact verification passed: {len(args.artifacts)} artifact(s) scanned.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
