#!/usr/bin/env python3
"""Scan final Zhifutong artifacts for token and secret leakage before submission."""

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
    ".env",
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
    "<api-key>",
    "<secret>",
    "${ZHIFUTONG_API_TOKEN}",
    "${ZHIFUTONG_IDENTITY_CONTEXT_SECRET}",
    "${ZHIFUTONG_LLM_API_KEY}",
    "${ZHIFUTONG_EMBED_API_KEY}",
    "${DIFY_API_KEY}",
    "$ZHIFUTONG_API_TOKEN",
    "$ZHIFUTONG_IDENTITY_CONTEXT_SECRET",
    "{{ZHIFUTONG_API_TOKEN}}",
    "{{ZHIFUTONG_IDENTITY_CONTEXT_SECRET}}",
    "{{ZHIFUTONG_LLM_API_KEY}}",
    "{{ZHIFUTONG_EMBED_API_KEY}}",
    "{{DIFY_API_KEY}}",
    "secret",
    "expected-token",
    "wrong-token",
    "secret-token",
    "replace-with-a-real-secret",
    "replace-with-a-real-32-char-plus-secret",
    "replace-me",
    "changeme",
    "change-me",
}
ALLOWED_TEST_TOKEN_PREFIXES = (
    "expected-token",
    "wrong-token",
    "secret-token",
)

BEARER_PATTERN = re.compile(
    r"[\"']?Authorization[\"']?\s*:\s*[\"']?Bearer\s+(?P<value>[A-Za-z0-9._~+/=$\-\{\}<>]+)",
    re.IGNORECASE,
)
API_TOKEN_QUERY_PATTERN = re.compile(r"(?<![A-Za-z0-9_])api_token=(?P<value>[^\s\"'<>`&]+)", re.IGNORECASE)
API_TOKEN_HEADER_PATTERN = re.compile(
    r"[\"']?X-API-Token[\"']?\s*:\s*[\"']?(?P<value>[A-Za-z0-9._~+/=$\-\{\}<>]+)",
    re.IGNORECASE,
)
IDENTITY_SIGNATURE_PATTERN = re.compile(
    r"X-Zhifutong-Identity-Signature\s*:\s*sha256=(?P<value>[a-f0-9]{32,})",
    re.IGNORECASE,
)
SECRET_ASSIGNMENT_PATTERN = re.compile(
    r"(?P<key>ZHIFUTONG_API_TOKEN|ZHIFUTONG_IDENTITY_CONTEXT_SECRET|ZHIFUTONG_LLM_API_KEY|ZHIFUTONG_EMBED_API_KEY|DIFY_API_KEY)"
    r"\s*=\s*(?P<value>[^\s\"'`]+)"
)
HIGH_CONFIDENCE_SECRET_PATTERNS = (
    ("private key", re.compile(r"-----BEGIN (?:RSA |OPENSSH |EC |DSA |ENCRYPTED )?PRIVATE KEY-----")),
    ("aws access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github token", re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{36,}\b")),
    ("openai-style api key", re.compile(r"\bsk-[A-Za-z0-9]{32,}\b")),
    ("jwt token", re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b")),
)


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
    if stripped.startswith("\\"):
        return True
    if stripped.startswith(ALLOWED_TEST_TOKEN_PREFIXES):
        return True
    return False


def should_scan_text(path: str) -> bool:
    name = Path(path).name
    return (
        name in {"Dockerfile"}
        or name.endswith(".env")
        or name.endswith(".env.example")
        or Path(path).suffix.lower() in TEXT_SUFFIXES
    )


def redact_source_label(source: str) -> str:
    redacted = BEARER_PATTERN.sub(r"Authorization: Bearer <token>", source)
    redacted = API_TOKEN_QUERY_PATTERN.sub(r"api_token=<token>", redacted)
    redacted = API_TOKEN_HEADER_PATTERN.sub(r"X-API-Token: <token>", redacted)
    redacted = IDENTITY_SIGNATURE_PATTERN.sub(
        "X-Zhifutong-Identity-Signature: sha256=<signature>",
        redacted,
    )
    redacted = SECRET_ASSIGNMENT_PATTERN.sub(r"\g<key>=<token>", redacted)
    for label, pattern in HIGH_CONFIDENCE_SECRET_PATTERNS:
        replacement = "[REDACTED_" + label.upper().replace(" ", "_") + "]"
        redacted = pattern.sub(replacement, redacted)
    return redacted


def scan_text(source: str, text: str) -> list[Finding]:
    findings: list[Finding] = []
    safe_source = redact_source_label(source)
    for line_number, line in enumerate(text.splitlines(), start=1):
        for label, pattern in (
            ("bearer token", BEARER_PATTERN),
            ("api_token query value", API_TOKEN_QUERY_PATTERN),
            ("x-api-token header", API_TOKEN_HEADER_PATTERN),
        ):
            for match in pattern.finditer(line):
                value = match.group("value")
                if not token_value_allowed(value):
                    findings.append(Finding(f"{safe_source}:{line_number}", f"possible {label} leak"))
        if IDENTITY_SIGNATURE_PATTERN.search(line):
            findings.append(Finding(f"{safe_source}:{line_number}", "possible identity signature header leak"))
        for match in SECRET_ASSIGNMENT_PATTERN.finditer(line):
            key = match.group("key")
            value = match.group("value")
            if not token_value_allowed(value):
                findings.append(Finding(f"{safe_source}:{line_number}", f"possible {key} assignment leak"))
        for label, pattern in HIGH_CONFIDENCE_SECRET_PATTERNS:
            if pattern.search(line):
                findings.append(Finding(f"{safe_source}:{line_number}", f"possible {label} leak"))
    return findings


def scan_plain_file(path: Path) -> list[Finding]:
    findings = scan_text(str(path), str(path))
    if not path.is_file():
        findings.append(Finding(redact_source_label(str(path)), "artifact file is missing"))
        return findings
    if not should_scan_text(path.name):
        return findings
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return findings
    findings.extend(scan_text(str(path), text))
    return findings


def scan_zip_file(path: Path) -> list[Finding]:
    findings: list[Finding] = []
    findings.extend(scan_text(str(path), str(path)))
    try:
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                if name.endswith("/"):
                    continue
                findings.extend(scan_text(f"{path}!{name}", name))
                if not should_scan_text(name):
                    continue
                try:
                    text = archive.read(name).decode("utf-8")
                except UnicodeDecodeError:
                    continue
                findings.extend(scan_text(f"{path}!{name}", text))
    except zipfile.BadZipFile as exc:
        findings.append(Finding(redact_source_label(str(path)), f"invalid zip file: {exc}"))
        return findings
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
    parser = argparse.ArgumentParser(description="Scan final Zhifutong artifacts for token and secret leakage.")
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
