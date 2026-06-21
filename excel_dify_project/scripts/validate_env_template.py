#!/usr/bin/env python3
"""Validate the publishable Zhifutong environment template.

This script checks ``.env.example`` before release so the shared template stays
complete, safe by default, and free of real secrets.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TEMPLATE = PROJECT_ROOT / ".env.example"

REQUIRED_KEYS = (
    "ZHIFUTONG_MAX_UPLOAD_MB",
    "ZHIFUTONG_DEBUG_ERRORS",
    "ZHIFUTONG_ALLOWED_ORIGINS",
    "ZHIFUTONG_ALLOW_HISTORICAL_OUTPUTS",
    "ZHIFUTONG_API_TOKEN",
    "ZHIFUTONG_DEFAULT_ROLE",
    "ZHIFUTONG_TRUST_PROXY_HEADERS",
    "ZHIFUTONG_IDENTITY_CONTEXT_SECRET",
    "ZHIFUTONG_EXPORT_RAW_DETAIL",
    "ZHIFUTONG_OUTPUT_TTL_HOURS",
    "ZHIFUTONG_AUDIT_LOG_ENABLED",
    "ZHIFUTONG_AUDIT_LOG_PATH",
    "ZHIFUTONG_AUDIT_RETENTION_DAYS",
    "ZHIFUTONG_LLM_REDACTION_ENABLED",
    "ZHIFUTONG_LLM_ENABLED",
    "ZHIFUTONG_LLM_API_KEY",
    "ZHIFUTONG_LLM_BASE_URL",
    "ZHIFUTONG_LLM_MODEL",
    "ZHIFUTONG_LLM_TIMEOUT_SEC",
    "ZHIFUTONG_RAG_ENABLED",
    "ZHIFUTONG_EMBED_PROVIDER",
    "ZHIFUTONG_LOCAL_EMBED_MODEL",
    "ZHIFUTONG_EMBED_API_KEY",
    "ZHIFUTONG_EMBED_BASE_URL",
    "ZHIFUTONG_EMBED_MODEL",
    "ZHIFUTONG_EMBED_TIMEOUT_SEC",
    "DIFY_API_BASE_URL",
    "DIFY_API_KEY",
)

EXPECTED_BOOLEAN_DEFAULTS = {
    "ZHIFUTONG_DEBUG_ERRORS": "0",
    "ZHIFUTONG_ALLOW_HISTORICAL_OUTPUTS": "0",
    "ZHIFUTONG_TRUST_PROXY_HEADERS": "0",
    "ZHIFUTONG_EXPORT_RAW_DETAIL": "0",
    "ZHIFUTONG_AUDIT_LOG_ENABLED": "1",
    "ZHIFUTONG_LLM_REDACTION_ENABLED": "1",
    "ZHIFUTONG_LLM_ENABLED": "0",
    "ZHIFUTONG_RAG_ENABLED": "0",
}

SECRET_KEYS = {
    "ZHIFUTONG_API_TOKEN",
    "ZHIFUTONG_IDENTITY_CONTEXT_SECRET",
    "ZHIFUTONG_LLM_API_KEY",
    "ZHIFUTONG_EMBED_API_KEY",
    "DIFY_API_KEY",
}

PLACEHOLDER_VALUES = {
    "",
    "<token>",
    "<api-key>",
    "<secret>",
    "${ZHIFUTONG_API_TOKEN}",
    "{{ZHIFUTONG_API_TOKEN}}",
    "replace-with-a-real-secret",
    "replace-me",
    "changeme",
    "change-me",
    "demo-token",
    "secret-token",
    "test-token",
}

PLACEHOLDER_MARKERS = ("example", "placeholder", "replace", "changeme", "change-me", "your-")
ALLOWED_ROLES = {"admin", "employment_admin", "college_operator", "consult_admin", "auditor"}
ALLOWED_EMBED_PROVIDERS = {"auto", "local", "openai"}
HIGH_CONFIDENCE_SECRET_PATTERNS = (
    re.compile(r"-----BEGIN (?:RSA |OPENSSH |EC |DSA |ENCRYPTED )?PRIVATE KEY-----"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{36,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9]{32,}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b"),
)


@dataclass(frozen=True)
class EnvEntry:
    key: str
    value: str
    line_number: int


@dataclass(frozen=True)
class Finding:
    key: str
    line_number: int | None
    message: str

    def format(self) -> str:
        location = f"{self.key}:{self.line_number}" if self.line_number else self.key
        return f"{location}: {self.message}"


def normalize_value(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def parse_env_template(path: Path) -> tuple[dict[str, EnvEntry], list[Finding]]:
    entries: dict[str, EnvEntry] = {}
    findings: list[Finding] = []
    for line_number, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line.removeprefix("export ").strip()
        if "=" not in line:
            findings.append(Finding("<parse>", line_number, "line is not a KEY=value assignment"))
            continue
        key, raw_value = line.split("=", 1)
        key = key.strip()
        value = normalize_value(raw_value)
        if not key:
            findings.append(Finding("<parse>", line_number, "empty environment variable name"))
            continue
        if key in entries:
            findings.append(Finding(key, line_number, f"duplicate key, first defined on line {entries[key].line_number}"))
            continue
        entries[key] = EnvEntry(key=key, value=value, line_number=line_number)
    return entries, findings


def int_value(entry: EnvEntry, findings: list[Finding]) -> int | None:
    try:
        return int(entry.value)
    except ValueError:
        findings.append(Finding(entry.key, entry.line_number, "value must be an integer"))
        return None


def is_placeholder_secret(value: str) -> bool:
    value = value.strip()
    lowered = value.lower()
    if lowered in PLACEHOLDER_VALUES:
        return True
    if value.startswith("${") or value.startswith("{{") or value.startswith("<"):
        return True
    return any(marker in lowered for marker in PLACEHOLDER_MARKERS)


def validate_secret(entry: EnvEntry, findings: list[Finding]) -> None:
    value = entry.value.strip()
    if is_placeholder_secret(value):
        return
    findings.append(
        Finding(
            entry.key,
            entry.line_number,
            f"template secret must be empty or an obvious placeholder, got non-placeholder value of length {len(value)}",
        )
    )


def validate_url(entry: EnvEntry, findings: list[Finding], *, allow_empty: bool) -> None:
    value = entry.value.strip()
    if not value and allow_empty:
        return
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.netloc:
        findings.append(Finding(entry.key, entry.line_number, "URL template value must be empty or an HTTPS URL"))


def validate_allowed_origins(entry: EnvEntry, findings: list[Finding]) -> None:
    origins = [origin.strip() for origin in entry.value.split(",") if origin.strip()]
    if not origins:
        findings.append(Finding(entry.key, entry.line_number, "must include local demo origins"))
        return
    if "*" in origins:
        findings.append(Finding(entry.key, entry.line_number, "must not use wildcard CORS origins"))
    for origin in origins:
        parsed = urlparse(origin)
        if parsed.hostname not in {"127.0.0.1", "localhost"}:
            findings.append(
                Finding(entry.key, entry.line_number, "template CORS origins must stay limited to localhost")
            )
            return


def validate_template(path: Path) -> list[Finding]:
    if not path.exists():
        return [Finding(str(path), None, "template file does not exist")]

    entries, findings = parse_env_template(path)

    for key in REQUIRED_KEYS:
        if key not in entries:
            findings.append(Finding(key, None, "required key is missing from .env.example"))

    for key, expected in EXPECTED_BOOLEAN_DEFAULTS.items():
        entry = entries.get(key)
        if entry and entry.value != expected:
            findings.append(Finding(key, entry.line_number, f"safe default must be {expected}"))

    for key in SECRET_KEYS:
        entry = entries.get(key)
        if entry:
            validate_secret(entry, findings)

    for key, entry in entries.items():
        if any(pattern.search(entry.value) for pattern in HIGH_CONFIDENCE_SECRET_PATTERNS):
            findings.append(Finding(key, entry.line_number, "value looks like a high-confidence secret literal"))

    upload = entries.get("ZHIFUTONG_MAX_UPLOAD_MB")
    if upload:
        upload_mb = int_value(upload, findings)
        if upload_mb is not None and not 1 <= upload_mb <= 50:
            findings.append(Finding(upload.key, upload.line_number, "template upload limit must be between 1 and 50 MB"))

    output_ttl = entries.get("ZHIFUTONG_OUTPUT_TTL_HOURS")
    if output_ttl:
        ttl_hours = int_value(output_ttl, findings)
        if ttl_hours is not None and not 1 <= ttl_hours <= 168:
            findings.append(Finding(output_ttl.key, output_ttl.line_number, "template output TTL must be between 1 and 168 hours"))

    audit_retention = entries.get("ZHIFUTONG_AUDIT_RETENTION_DAYS")
    if audit_retention:
        retention_days = int_value(audit_retention, findings)
        if retention_days is not None and not 1 <= retention_days <= 365:
            findings.append(Finding(audit_retention.key, audit_retention.line_number, "audit retention must be between 1 and 365 days"))

    allowed_origins = entries.get("ZHIFUTONG_ALLOWED_ORIGINS")
    if allowed_origins:
        validate_allowed_origins(allowed_origins, findings)

    default_role = entries.get("ZHIFUTONG_DEFAULT_ROLE")
    if default_role:
        if default_role.value not in ALLOWED_ROLES:
            findings.append(Finding(default_role.key, default_role.line_number, "default role is not in the allowed role set"))
        if default_role.value == "admin":
            findings.append(Finding(default_role.key, default_role.line_number, "template default role must not be admin"))

    audit_log_path = entries.get("ZHIFUTONG_AUDIT_LOG_PATH")
    if audit_log_path and Path(audit_log_path.value).is_absolute():
        findings.append(Finding(audit_log_path.key, audit_log_path.line_number, "template audit log path must be relative"))

    embed_provider = entries.get("ZHIFUTONG_EMBED_PROVIDER")
    if embed_provider and embed_provider.value not in ALLOWED_EMBED_PROVIDERS:
        findings.append(Finding(embed_provider.key, embed_provider.line_number, "unknown embedding provider"))

    for key in ("ZHIFUTONG_LLM_BASE_URL", "ZHIFUTONG_EMBED_BASE_URL"):
        entry = entries.get(key)
        if entry:
            validate_url(entry, findings, allow_empty=False)
    dify_base_url = entries.get("DIFY_API_BASE_URL")
    if dify_base_url:
        validate_url(dify_base_url, findings, allow_empty=True)

    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate the Zhifutong .env.example template.")
    parser.add_argument("--template", type=Path, default=DEFAULT_TEMPLATE)
    args = parser.parse_args()

    findings = validate_template(args.template)
    if findings:
        print("Environment template validation failed:")
        for finding in findings:
            print(f"- {finding.format()}")
        return 1

    print(f"Environment template validation passed: {args.template}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
