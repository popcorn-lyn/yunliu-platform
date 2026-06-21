#!/usr/bin/env python3
"""Validate the Zhifutong platform knowledge-base manifest."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Iterable


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
DEFAULT_MANIFEST = REPO_ROOT / "docs" / "platform" / "knowledge_base_manifest.json"
APP_CONFIG = REPO_ROOT / "docs" / "platform" / "app_config.json"
EVIDENCE_TEMPLATE = REPO_ROOT / "docs" / "platform" / "evidence_template.json"


SENSITIVE_VALUE_PATTERNS = {
    "literal_bearer_token": re.compile(
        r"Bearer\s+(?!(?:\$\{|\{\{|<token>|replace-with-a-real-secret))[A-Za-z0-9._~+/=-]{12,}",
        re.IGNORECASE,
    ),
    "api_token_assignment": re.compile(r"ZHIFUTONG_API_TOKEN\s*=\s*(?!\$\{|<|replace-with)\S+", re.IGNORECASE),
    "phone_number": re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"),
    "id_card": re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)"),
    "email": re.compile(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
}


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def flatten_strings(value: Any, prefix: str = "$") -> Iterable[tuple[str, str]]:
    if isinstance(value, str):
        yield prefix, value
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from flatten_strings(item, f"{prefix}[{index}]")
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from flatten_strings(item, f"{prefix}.{key}")


def scan_sensitive_strings(value: Any, errors: list[str]) -> None:
    for path, text in flatten_strings(value):
        for label, pattern in SENSITIVE_VALUE_PATTERNS.items():
            if pattern.search(text):
                errors.append(f"{path} contains sensitive-looking value: {label}")


def ids_from(items: list[dict[str, Any]], field: str = "id") -> set[str]:
    return {str(item.get(field, "")) for item in items if isinstance(item, dict) and item.get(field)}


def evidence_id_sets(evidence: dict[str, Any]) -> tuple[set[str], set[str], set[str]]:
    configuration_ids = ids_from(evidence.get("configuration_evidence", []))
    acceptance_ids = ids_from(evidence.get("acceptance_cases", []))
    security = evidence.get("security_confirmations", {})
    security_ids = set(security) if isinstance(security, dict) else set()
    return configuration_ids, acceptance_ids, security_ids


def validate_knowledge_base_manifest(manifest_path: Path = DEFAULT_MANIFEST) -> list[str]:
    errors: list[str] = []
    manifest = load_json(manifest_path)
    app_config = load_json(APP_CONFIG)
    evidence = load_json(EVIDENCE_TEMPLATE)

    if manifest.get("schema_version") != "zhifutong.knowledge_base_manifest.v1":
        errors.append("schema_version must be zhifutong.knowledge_base_manifest.v1")
    if manifest.get("platform_url") != "https://chat.dlut.edu.cn/":
        errors.append("platform_url must be https://chat.dlut.edu.cn/")

    app_kb = app_config.get("knowledge_base", {})
    if manifest.get("name") != app_kb.get("name"):
        errors.append("name must match app_config.knowledge_base.name")

    folders = manifest.get("folders", [])
    if not isinstance(folders, list) or not folders:
        errors.append("folders must be a non-empty list")
        folders = []
    folder_names = [str(folder.get("name", "")) for folder in folders if isinstance(folder, dict)]
    if folder_names != app_kb.get("folders", []):
        errors.append("folders names must match app_config.knowledge_base.folders order")
    folder_ids = ids_from(folders)
    if len(folder_ids) != len(folders):
        errors.append("folders must have unique non-empty ids")
    for folder in folders:
        if not isinstance(folder, dict):
            errors.append("folders entries must be objects")
            continue
        folder_id = str(folder.get("id", ""))
        if folder.get("required") is not True:
            errors.append(f"folders.{folder_id}.required must be true")
        if not isinstance(folder.get("document_topics"), list) or not folder.get("document_topics"):
            errors.append(f"folders.{folder_id}.document_topics must be a non-empty list")
        if not str(folder.get("quality_gate", "")).strip():
            errors.append(f"folders.{folder_id}.quality_gate is required")

    if manifest.get("retrieval") != app_kb.get("retrieval"):
        errors.append("retrieval must match app_config.knowledge_base.retrieval")

    app_quality_rules = set(app_kb.get("quality_rules", []))
    manifest_quality_rules = set(manifest.get("quality_rules", []))
    missing_quality_rules = sorted(app_quality_rules - manifest_quality_rules)
    if missing_quality_rules:
        errors.append("quality_rules missing app_config rules: " + "; ".join(missing_quality_rules))

    source_governance = manifest.get("source_governance", {})
    if not isinstance(source_governance, dict):
        errors.append("source_governance must be an object")
        source_governance = {}
    for key in ("setup_doc", "policy_sources_template", "policy_sources", "validator", "sync_helper"):
        value = str(source_governance.get(key, "")).strip()
        if not value:
            errors.append(f"source_governance.{key} is required")
            continue
        if not (REPO_ROOT / value).exists():
            errors.append(f"source_governance.{key} path is missing: {value}")
    if not isinstance(source_governance.get("rules"), list) or not source_governance.get("rules"):
        errors.append("source_governance.rules must be a non-empty list")

    privacy_requirements = manifest.get("privacy_requirements", [])
    if not isinstance(privacy_requirements, list) or len(privacy_requirements) < 4:
        errors.append("privacy_requirements must contain at least four requirements")
    if not any("真实学生" in str(item) for item in privacy_requirements):
        errors.append("privacy_requirements must mention real student data restrictions")

    configuration_ids, acceptance_ids, security_ids = evidence_id_sets(evidence)
    acceptance_mapping = manifest.get("acceptance_mapping", {})
    if not isinstance(acceptance_mapping, dict):
        errors.append("acceptance_mapping must be an object")
        acceptance_mapping = {}
    if acceptance_mapping.get("configuration_evidence_id") not in configuration_ids:
        errors.append("acceptance_mapping.configuration_evidence_id must reference evidence_template")
    if acceptance_mapping.get("acceptance_case_id") not in acceptance_ids:
        errors.append("acceptance_mapping.acceptance_case_id must reference evidence_template")
    if acceptance_mapping.get("security_confirmation_id") not in security_ids:
        errors.append("acceptance_mapping.security_confirmation_id must reference evidence_template")
    if acceptance_mapping.get("screenshot") != "screenshots/03_knowledge_base.png":
        errors.append("acceptance_mapping.screenshot must be screenshots/03_knowledge_base.png")
    if acceptance_mapping.get("operator_task_id") != "configure_knowledge_base":
        errors.append("acceptance_mapping.operator_task_id must be configure_knowledge_base")

    commands = "\n".join(str(command) for command in manifest.get("verification_commands", []))
    for expected in (
        "validate_knowledge_base_manifest.py",
        "validate_policy_sources.py",
        "prepare_platform_operator_pack.py",
    ):
        if expected not in commands:
            errors.append(f"verification_commands must include {expected}")

    if manifest.get("does_not_include_private_materials") is not True:
        errors.append("does_not_include_private_materials must be true")
    scan_sensitive_strings(manifest, errors)
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Zhifutong knowledge-base manifest.")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    args = parser.parse_args()

    try:
        errors = validate_knowledge_base_manifest(args.manifest)
    except Exception as exc:
        print(f"knowledge-base manifest validation failed: {exc}", file=sys.stderr)
        return 1

    if errors:
        print("Knowledge-base manifest validation failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    print("Knowledge-base manifest validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
