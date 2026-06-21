#!/usr/bin/env python3
"""Validate governed policy source lists for knowledge-base updates."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
DEFAULT_TEMPLATE = REPO_ROOT / "docs" / "policy_sources.template.json"
DEFAULT_REAL_SOURCES = REPO_ROOT / "docs" / "policy_sources.json"

ALLOWED_FILE_TYPES = {"html", "pdf", "docx", "txt", "md"}
ALLOWED_UPDATE_FREQUENCIES = {"daily", "weekly", "monthly", "manual"}
ALLOWED_ACCESS_REQUIREMENTS = {"public", "approved"}
PII_SAFE_MARKERS = ("不含", "不得包含", "不抓取", "脱敏", "人工复核")


@dataclass(frozen=True)
class Finding:
    source: str
    message: str

    def format(self) -> str:
        return f"{self.source}: {self.message}"


def load_json(path: Path) -> tuple[dict[str, Any] | None, list[Finding]]:
    if not path.exists():
        return None, [Finding(str(path), "file does not exist")]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return None, [Finding(f"{path}:{exc.lineno}", f"invalid JSON: {exc.msg}")]
    if not isinstance(data, dict):
        return None, [Finding(str(path), "top-level value must be an object")]
    return data, []


def first_value(item: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in item:
            return item[key]
    return None


def source_label(index: int, item: Any) -> str:
    if isinstance(item, dict):
        name = first_value(item, "名称", "name")
        if isinstance(name, str) and name.strip():
            return f"sources[{index}] {name.strip()}"
    return f"sources[{index}]"


def is_placeholder_host(hostname: str) -> bool:
    lowered = hostname.lower()
    return lowered in {"example.com", "example.edu", "example.edu.cn", "example.gov.cn"} or lowered.endswith(".example")


def validate_name(label: str, name: Any) -> list[Finding]:
    if not isinstance(name, str) or not name.strip():
        return [Finding(label, "name/名称 is required")]
    if len(name.strip()) < 4:
        return [Finding(label, "name/名称 is too short to identify a policy source")]
    return []


def validate_url(label: str, url: Any, *, allow_placeholders: bool) -> list[Finding]:
    findings: list[Finding] = []
    if not isinstance(url, str) or not url.strip():
        return [Finding(label, "list_url/列表页URL is required")]
    parsed = urlparse(url.strip())
    if parsed.scheme != "https" or not parsed.netloc:
        findings.append(Finding(label, "list_url/列表页URL must be an absolute HTTPS URL"))
        return findings
    if parsed.username or parsed.password:
        findings.append(Finding(label, "list_url/列表页URL must not include credentials"))
    if parsed.fragment:
        findings.append(Finding(label, "list_url/列表页URL must not include a fragment"))
    if parsed.hostname and is_placeholder_host(parsed.hostname) and not allow_placeholders:
        findings.append(Finding(label, "placeholder example host is only allowed in the template"))
    return findings


def validate_file_types(label: str, file_types: Any) -> list[Finding]:
    if not isinstance(file_types, list) or not file_types:
        return [Finding(label, "file_types/文件类型 must be a non-empty list")]
    normalized = [str(item).strip().lower() for item in file_types if str(item).strip()]
    findings: list[Finding] = []
    if len(normalized) != len(file_types):
        findings.append(Finding(label, "file_types/文件类型 must only contain non-empty strings"))
    unsupported = sorted(set(normalized) - ALLOWED_FILE_TYPES)
    if unsupported:
        findings.append(Finding(label, "unsupported file types: " + ", ".join(unsupported)))
    return findings


def validate_bool(label: str, enabled: Any) -> list[Finding]:
    if isinstance(enabled, bool):
        return []
    return [Finding(label, "enabled/启用 must be true or false")]


def validate_frequency(label: str, frequency: Any) -> list[Finding]:
    if not isinstance(frequency, str) or frequency.strip().lower() not in ALLOWED_UPDATE_FREQUENCIES:
        return [Finding(label, "update_frequency/更新频率 must be daily, weekly, monthly, or manual")]
    return []


def validate_access(label: str, access: Any, enabled: Any) -> list[Finding]:
    if not isinstance(access, str):
        return [Finding(label, "access_requirement/访问要求 is required")]
    normalized = access.strip().lower()
    if normalized not in ALLOWED_ACCESS_REQUIREMENTS:
        return [Finding(label, "access_requirement/访问要求 must be public or approved")]
    if enabled is True and normalized not in ALLOWED_ACCESS_REQUIREMENTS:
        return [Finding(label, "enabled sources must be public or approved")]
    return []


def validate_pii_policy(label: str, pii_policy: Any) -> list[Finding]:
    if not isinstance(pii_policy, str) or not pii_policy.strip():
        return [Finding(label, "pii_policy/个人信息规则 is required")]
    if not any(marker in pii_policy for marker in PII_SAFE_MARKERS):
        return [Finding(label, "pii_policy/个人信息规则 must describe exclusion, redaction, or manual review")]
    return []


def validate_source(index: int, item: Any, *, allow_placeholders: bool) -> list[Finding]:
    label = source_label(index, item)
    if not isinstance(item, dict):
        return [Finding(label, "source item must be an object")]
    name = first_value(item, "名称", "name")
    url = first_value(item, "列表页URL", "list_url")
    file_types = first_value(item, "文件类型", "file_types")
    enabled = first_value(item, "启用", "enabled")
    frequency = first_value(item, "更新频率", "update_frequency")
    access = first_value(item, "访问要求", "access_requirement")
    pii_policy = first_value(item, "个人信息规则", "pii_policy")

    findings: list[Finding] = []
    findings.extend(validate_name(label, name))
    findings.extend(validate_url(label, url, allow_placeholders=allow_placeholders))
    findings.extend(validate_file_types(label, file_types))
    findings.extend(validate_bool(label, enabled))
    findings.extend(validate_frequency(label, frequency))
    findings.extend(validate_access(label, access, enabled))
    findings.extend(validate_pii_policy(label, pii_policy))
    return findings


def validate_policy_sources(path: Path, *, allow_placeholders: bool = False) -> list[Finding]:
    data, findings = load_json(path)
    if data is None:
        return findings
    sources = data.get("sources")
    if not isinstance(sources, list) or not sources:
        return findings + [Finding(str(path), "sources must be a non-empty list")]
    for index, item in enumerate(sources):
        findings.extend(validate_source(index, item, allow_placeholders=allow_placeholders))
    return findings


def validate_default_sources() -> list[Finding]:
    findings = validate_policy_sources(DEFAULT_TEMPLATE, allow_placeholders=True)
    if DEFAULT_REAL_SOURCES.exists():
        findings.extend(validate_policy_sources(DEFAULT_REAL_SOURCES, allow_placeholders=False))
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Zhifutong knowledge-base policy source governance files.")
    parser.add_argument("--sources", type=Path, default=None, help="Source JSON file. Defaults to template and optional docs/policy_sources.json.")
    parser.add_argument("--allow-placeholders", action="store_true", help="Allow example placeholder hosts.")
    args = parser.parse_args()

    if args.sources:
        allow_placeholders = args.allow_placeholders or args.sources.name.endswith(".template.json")
        findings = validate_policy_sources(args.sources, allow_placeholders=allow_placeholders)
    else:
        findings = validate_default_sources()

    if findings:
        print("Policy source validation failed:", file=sys.stderr)
        for finding in findings:
            print(f"- {finding.format()}", file=sys.stderr)
        return 1

    print("Policy source validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
