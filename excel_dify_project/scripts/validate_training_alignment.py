#!/usr/bin/env python3
"""Validate alignment with the DLUT agent platform training requirements."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
DEFAULT_MATRIX = REPO_ROOT / "docs" / "platform" / "training_alignment.json"

REQUIRED_REQUIREMENT_IDS = {
    "complete_agent_application",
    "four_question_definition",
    "platform_primary_entry",
    "model_and_prompt_boundaries",
    "recommended_questions",
    "knowledge_base_quality",
    "plugin_api_integration",
    "code_block_processing",
    "workflow_orchestration",
    "debug_publish_and_acceptance",
    "logs_statistics_and_audit",
    "team_only_permissions",
    "platform_evidence_package",
}


def load_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{path} is invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError(f"{path} root must be a JSON object")
    return data


def resolve_repo_path(path_value: str) -> Path:
    candidate = Path(path_value)
    if candidate.is_absolute():
        raise RuntimeError(f"alignment evidence path must be repo-relative: {path_value}")
    resolved = (REPO_ROOT / candidate).resolve()
    repo_root = REPO_ROOT.resolve()
    if not resolved.is_relative_to(repo_root):
        raise RuntimeError(f"alignment evidence path escapes repository: {path_value}")
    return resolved


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise RuntimeError(f"{path} must be a UTF-8 text artifact") from exc


def validate_evidence_item(requirement_id: str, index: int, item: Any, errors: list[str]) -> None:
    if not isinstance(item, dict):
        errors.append(f"{requirement_id}.evidence[{index}] must be an object")
        return

    path_value = item.get("path")
    if not isinstance(path_value, str) or not path_value.strip():
        errors.append(f"{requirement_id}.evidence[{index}].path is required")
        return

    try:
        path = resolve_repo_path(path_value)
    except RuntimeError as exc:
        errors.append(str(exc))
        return
    if not path.is_file():
        errors.append(f"{requirement_id}.evidence[{index}] missing file: {path_value}")
        return

    keywords = item.get("keywords")
    if not isinstance(keywords, list) or not keywords:
        errors.append(f"{requirement_id}.evidence[{index}].keywords must be a non-empty list")
        return

    text = read_text(path)
    for keyword_index, keyword in enumerate(keywords):
        if not isinstance(keyword, str) or not keyword.strip():
            errors.append(
                f"{requirement_id}.evidence[{index}].keywords[{keyword_index}] must be a non-empty string"
            )
        elif keyword not in text:
            errors.append(
                f"{requirement_id}.evidence[{index}] missing keyword {keyword!r} in {path_value}"
            )


def validate_requirement(item: Any, index: int, seen_ids: set[str], errors: list[str]) -> None:
    if not isinstance(item, dict):
        errors.append(f"requirements[{index}] must be an object")
        return

    requirement_id = item.get("id")
    if not isinstance(requirement_id, str) or not requirement_id.strip():
        errors.append(f"requirements[{index}].id is required")
        return
    if requirement_id in seen_ids:
        errors.append(f"duplicate requirement id: {requirement_id}")
    seen_ids.add(requirement_id)

    pages = item.get("training_pages")
    if not isinstance(pages, list) or not pages or not all(isinstance(page, int) and page > 0 for page in pages):
        errors.append(f"{requirement_id}.training_pages must be a non-empty list of positive integers")

    requirement = item.get("requirement")
    if not isinstance(requirement, str) or len(requirement.strip()) < 10:
        errors.append(f"{requirement_id}.requirement must describe the training requirement")

    evidence = item.get("evidence")
    if not isinstance(evidence, list) or not evidence:
        errors.append(f"{requirement_id}.evidence must be a non-empty list")
        return

    for evidence_index, evidence_item in enumerate(evidence):
        validate_evidence_item(requirement_id, evidence_index, evidence_item, errors)


def validate_training_alignment(matrix_path: Path = DEFAULT_MATRIX) -> list[str]:
    errors: list[str] = []
    matrix = load_json(matrix_path)

    if matrix.get("schema_version") != "zhifutong.training_alignment.v1":
        errors.append("schema_version must be zhifutong.training_alignment.v1")
    if "大连理工大学" not in str(matrix.get("source_document", "")):
        errors.append("source_document must reference the DLUT training material")

    requirements = matrix.get("requirements")
    if not isinstance(requirements, list):
        errors.append("requirements must be a list")
        return errors

    seen_ids: set[str] = set()
    for index, item in enumerate(requirements):
        validate_requirement(item, index, seen_ids, errors)

    missing = sorted(REQUIRED_REQUIREMENT_IDS - seen_ids)
    unknown = sorted(seen_ids - REQUIRED_REQUIREMENT_IDS)
    if missing:
        errors.append("missing required training requirement ids: " + ", ".join(missing))
    if unknown:
        errors.append("unknown training requirement ids: " + ", ".join(unknown))

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Zhifutong training alignment matrix.")
    parser.add_argument("--matrix", type=Path, default=DEFAULT_MATRIX)
    args = parser.parse_args()

    try:
        errors = validate_training_alignment(args.matrix)
    except Exception as exc:
        print(f"training alignment validation failed: {exc}", file=sys.stderr)
        return 1

    if errors:
        print("Training alignment validation failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    print("Training alignment validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
