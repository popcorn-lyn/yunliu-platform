#!/usr/bin/env python3
"""Validate the copy-paste platform setup package."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Iterable


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
DEFAULT_CONFIG = REPO_ROOT / "docs" / "platform" / "app_config.json"
PLUGIN_MANIFEST = REPO_ROOT / "docs" / "platform" / "plugin_manifest.json"
EVIDENCE_TEMPLATE = REPO_ROOT / "docs" / "platform" / "evidence_template.json"

REQUIRED_PLUGIN_IDS = {"employment_analyze", "notice_generate", "consult_ask"}
REQUIRED_INTENTS = {"employment_analysis", "notice_generation", "consult_qa"}
REQUIRED_CODE_BLOCKS = {
    "extract_employment_summary",
    "normalize_notice_metadata",
    "decide_consult_handoff",
}
REQUIRED_ACCEPTANCE_COMMAND_MARKERS = {
    "setup_bundle_command": [
        "export_platform_setup_bundle.py",
        "--output /tmp/zhifutong_platform_setup_bundle.md",
    ],
    "evidence_init_command": [
        "init_platform_evidence.py",
        "--backend-base-url https://your-demo-domain.example",
    ],
    "evidence_report_command": [
        "platform_evidence_report.py",
        "--evidence ../platform_evidence/evidence.json",
        "--output /tmp/zhifutong_platform_evidence_gap_report.md",
    ],
    "readiness_command": [
        "platform_readiness.py",
        "--output /tmp/zhifutong_platform_readiness.json",
    ],
    "remote_smoke_command": [
        "remote_platform_smoke.py",
        "--base-url https://your-demo-domain.example",
        "--token-env ZHIFUTONG_API_TOKEN",
        "--identity-secret-env ZHIFUTONG_IDENTITY_CONTEXT_SECRET",
        "--output /tmp/zhifutong_remote_smoke.json",
    ],
    "remote_smoke_evidence_command": [
        "record_remote_smoke_evidence.py",
        "--evidence ../platform_evidence/evidence.json",
        "--remote-smoke /tmp/zhifutong_remote_smoke.json",
        "--force",
    ],
    "final_readiness_command": [
        "platform_readiness.py",
        "--evidence ../platform_evidence/evidence.json",
        "--remote-smoke ../platform_evidence/reports/remote_smoke.json",
        "--require-evidence",
        "--require-remote-smoke",
        "--require-clean",
    ],
    "final_gate_command": [
        "final_product_gate.py",
        "--evidence ../platform_evidence/evidence.json",
        "--remote-smoke ../platform_evidence/reports/remote_smoke.json",
        "--gate-output /tmp/zhifutong_final_product_gate.json",
    ],
}

SENSITIVE_PATTERNS = {
    "literal_bearer_token": re.compile(
        r"Bearer\s+(?!(?:\$\{|\{\{|<token>|replace-with-a-real-secret))[A-Za-z0-9._~+/=-]{12,}",
        re.IGNORECASE,
    ),
    "phone_number": re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"),
    "id_card": re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)"),
    "email": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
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


def scan_sensitive_strings(value: Any, errors: list[str], prefix: str = "$") -> None:
    for path, text in flatten_strings(value, prefix):
        for label, pattern in SENSITIVE_PATTERNS.items():
            if pattern.search(text):
                errors.append(f"{path} contains sensitive-looking value: {label}")


def ids_from(items: list[dict[str, Any]], field: str = "id") -> set[str]:
    return {str(item.get(field, "")) for item in items if item.get(field)}


def validate_acceptance_commands(acceptance: dict[str, Any], errors: list[str]) -> None:
    for key, markers in REQUIRED_ACCEPTANCE_COMMAND_MARKERS.items():
        command = str(acceptance.get(key, "")).strip()
        if not command:
            errors.append(f"acceptance.{key} is required")
            continue
        missing = [marker for marker in markers if marker not in command]
        if missing:
            errors.append(f"acceptance.{key} missing command markers: {', '.join(missing)}")


def validate_platform_setup(config_path: Path = DEFAULT_CONFIG) -> list[str]:
    errors: list[str] = []
    config = load_json(config_path)
    manifest = load_json(PLUGIN_MANIFEST)
    evidence = load_json(EVIDENCE_TEMPLATE)

    if config.get("schema_version") != "zhifutong.platform_app_config.v1":
        errors.append("schema_version must be zhifutong.platform_app_config.v1")

    app = config.get("app", {})
    if "智服通" not in str(app.get("name", "")):
        errors.append("app.name must identify 智服通")
    if app.get("publish_scope") != "team_only_during_competition":
        errors.append("app.publish_scope must be team_only_during_competition")
    if not str(app.get("platform_url", "")).startswith("https://chat.dlut.edu.cn/"):
        errors.append("app.platform_url must point to https://chat.dlut.edu.cn/")

    recommended_questions = config.get("recommended_questions", [])
    if len(recommended_questions) < 6:
        errors.append("recommended_questions must contain at least 6 questions")
    if len(recommended_questions) != len(set(recommended_questions)):
        errors.append("recommended_questions must be unique")

    kb = config.get("knowledge_base", {})
    if not kb.get("name"):
        errors.append("knowledge_base.name is required")
    if len(kb.get("folders", [])) < 4:
        errors.append("knowledge_base.folders must contain the four suggested folders")

    manifest_plugin_ids = ids_from(manifest.get("plugins", []))
    config_plugin_ids = ids_from(config.get("plugins", []))
    missing_plugins = REQUIRED_PLUGIN_IDS - config_plugin_ids
    if missing_plugins:
        errors.append("config.plugins missing required ids: " + ", ".join(sorted(missing_plugins)))
    unknown_plugins = config_plugin_ids - manifest_plugin_ids
    if unknown_plugins:
        errors.append("config.plugins contains ids absent from plugin manifest: " + ", ".join(sorted(unknown_plugins)))

    code_blocks = config.get("code_blocks", [])
    code_block_ids = ids_from(code_blocks)
    missing_blocks = REQUIRED_CODE_BLOCKS - code_block_ids
    if missing_blocks:
        errors.append("code_blocks missing required ids: " + ", ".join(sorted(missing_blocks)))

    for block in code_blocks:
        block_id = str(block.get("id", ""))
        path_value = block.get("path")
        if block.get("language") != "php":
            errors.append(f"code_blocks.{block_id}.language must be php")
        if not isinstance(path_value, str) or not path_value:
            errors.append(f"code_blocks.{block_id}.path is required")
            continue
        block_path = REPO_ROOT / path_value
        if not block_path.is_file():
            errors.append(f"code block file missing: {path_value}")
            continue
        text = block_path.read_text(encoding="utf-8")
        if "<?php" not in text:
            errors.append(f"{path_value} must be a PHP snippet")
        if "json_encode" not in text:
            errors.append(f"{path_value} must emit JSON")
        scan_sensitive_strings(text, errors, prefix=path_value)

    workflow = config.get("workflow", {})
    intents = workflow.get("intents", [])
    intent_ids = ids_from(intents)
    missing_intents = REQUIRED_INTENTS - intent_ids
    if missing_intents:
        errors.append("workflow.intents missing required ids: " + ", ".join(sorted(missing_intents)))
    if not workflow.get("intent_prompt"):
        errors.append("workflow.intent_prompt is required")

    for intent in intents:
        intent_id = str(intent.get("id", ""))
        plugin_id = intent.get("plugin_id")
        code_block = intent.get("code_block")
        if plugin_id not in config_plugin_ids:
            errors.append(f"workflow.intent {intent_id} references unknown plugin_id {plugin_id}")
        if code_block not in code_block_ids:
            errors.append(f"workflow.intent {intent_id} references unknown code_block {code_block}")
        if not intent.get("human_review_conditions"):
            errors.append(f"workflow.intent {intent_id} must define human_review_conditions")

    acceptance = config.get("acceptance", {})
    if acceptance.get("evidence_template") != "docs/platform/evidence_template.json":
        errors.append("acceptance.evidence_template must point to docs/platform/evidence_template.json")
    if evidence.get("schema_version") != "1.0":
        errors.append("evidence_template schema_version must be 1.0")
    validate_acceptance_commands(acceptance, errors)

    scan_sensitive_strings(config, errors)
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Zhifutong platform setup package.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args()

    try:
        errors = validate_platform_setup(args.config)
    except Exception as exc:
        print(f"platform setup validation failed: {exc}", file=sys.stderr)
        return 1

    if errors:
        print("Platform setup validation failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    print("Platform setup validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
