#!/usr/bin/env python3
"""Validate the Zhifutong product acceptance matrix."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
DEFAULT_MATRIX = REPO_ROOT / "docs" / "platform" / "product_acceptance_matrix.json"
DEFAULT_TRAINING_ALIGNMENT = REPO_ROOT / "docs" / "platform" / "training_alignment.json"
DEFAULT_EVIDENCE_TEMPLATE = REPO_ROOT / "docs" / "platform" / "evidence_template.json"
DEFAULT_APP_CONFIG = REPO_ROOT / "docs" / "platform" / "app_config.json"

REQUIRED_CASE_IDS = {
    "product_scope_and_platform_entry",
    "knowledge_base_quality_review",
    "employment_analysis_happy_path",
    "employment_quality_review",
    "notice_generation_review",
    "consult_hit_with_citations",
    "consult_miss_handoff",
    "sensitive_input_redaction",
    "team_permission_boundary",
    "question_logs_statistics_review",
    "remote_plugin_chain_and_final_gate",
}

REQUIRED_TRAINING_REQUIREMENTS = {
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

REQUIRED_EVIDENCE_REFS = {
    "configuration_evidence.agent_home",
    "configuration_evidence.recommended_questions",
    "configuration_evidence.knowledge_base",
    "configuration_evidence.employment_plugin",
    "configuration_evidence.notice_plugin",
    "configuration_evidence.consult_plugin",
    "configuration_evidence.workflow_overview",
    "configuration_evidence.team_permissions",
    "configuration_evidence.question_logs_statistics",
    "acceptance_cases.product_scope_and_platform_entry",
    "acceptance_cases.knowledge_base_quality_review",
    "acceptance_cases.employment_analysis_happy_path",
    "acceptance_cases.employment_quality_review",
    "acceptance_cases.notice_generation_review",
    "acceptance_cases.consult_hit_with_citations",
    "acceptance_cases.consult_miss_handoff",
    "acceptance_cases.sensitive_input_redaction",
    "acceptance_cases.team_permission_boundary",
    "acceptance_cases.question_logs_statistics_review",
    "acceptance_cases.remote_plugin_chain_and_final_gate",
    "security_confirmations.team_only_permissions",
    "security_confirmations.api_token_stored_as_secret",
    "security_confirmations.screenshots_redacted",
    "security_confirmations.sample_data_only",
    "security_confirmations.no_sensitive_logs",
    "security_confirmations.knowledge_base_desensitized",
}
REMOTE_FINAL_GATE_CASE_ID = "remote_plugin_chain_and_final_gate"
REMOTE_FINAL_REQUIRED_SURFACE_TERMS = {
    "/files",
    "/docs",
    "/redoc",
    "/openapi.json",
    "/download/",
    "/audit/events",
    "401/403",
    "xlsx",
}
REMOTE_FINAL_REQUIRED_AUTOMATED_CHECKS = {
    "remote_platform_smoke.py",
    "remote_platform_smoke.py.operational_surfaces_require_token",
    "remote_platform_smoke.py.download_endpoint_requires_token",
    "remote_platform_smoke.py.download_endpoint_allows_token",
    "remote_platform_smoke.py.audit_events_requires_auditor",
    "remote_platform_smoke.py.notice_sensitive_redaction",
    "remote_platform_smoke.py.consult_sensitive_redaction",
    "record_remote_smoke_evidence.py",
    "platform_readiness.py --require-evidence --require-remote-smoke --require-clean",
    "final_product_gate.py",
}
REMOTE_FINAL_REQUIRED_ALIGNMENT_TERMS = {
    "agent.backend_base_url",
    "reports/remote_smoke.json",
    "base_url",
}


def load_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{path} is invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError(f"{path} root must be a JSON object")
    return data


def string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str)]


def item_ids(items: Any) -> set[str]:
    if not isinstance(items, list):
        return set()
    return {item["id"] for item in items if isinstance(item, dict) and isinstance(item.get("id"), str)}


def evidence_refs_from_template(template: dict[str, Any]) -> set[str]:
    refs: set[str] = set()
    refs.update(f"configuration_evidence.{item_id}" for item_id in item_ids(template.get("configuration_evidence")))
    refs.update(f"acceptance_cases.{item_id}" for item_id in item_ids(template.get("acceptance_cases")))
    confirmations = template.get("security_confirmations")
    if isinstance(confirmations, dict):
        refs.update(f"security_confirmations.{key}" for key in confirmations)
    return refs


def app_plugin_ids(app_config: dict[str, Any]) -> set[str]:
    return item_ids(app_config.get("plugins"))


def app_workflow_intents(app_config: dict[str, Any]) -> set[str]:
    workflow = app_config.get("workflow")
    if not isinstance(workflow, dict):
        return set()
    intents = item_ids(workflow.get("intents"))
    fallback = workflow.get("fallback")
    if isinstance(fallback, dict) and isinstance(fallback.get("intent"), str):
        intents.add(fallback["intent"])
    return intents


def training_requirement_ids(training_alignment: dict[str, Any]) -> set[str]:
    return item_ids(training_alignment.get("requirements"))


def validate_non_empty_string(case_id: str, field: str, value: Any, errors: list[str], *, min_length: int = 1) -> None:
    if not isinstance(value, str) or len(value.strip()) < min_length:
        errors.append(f"{case_id}.{field} must be a non-empty string")


def validate_non_empty_string_list(case_id: str, field: str, value: Any, errors: list[str]) -> list[str]:
    items = string_list(value)
    if not items or len(items) != len(value or []):
        errors.append(f"{case_id}.{field} must be a non-empty list of strings")
    elif any(not item.strip() for item in items):
        errors.append(f"{case_id}.{field} must not contain blank strings")
    return items


def validate_case(
    case: Any,
    index: int,
    seen_ids: set[str],
    allowed_training_ids: set[str],
    allowed_evidence_refs: set[str],
    allowed_plugin_ids: set[str],
    allowed_workflow_intents: set[str],
    errors: list[str],
) -> dict[str, set[str]]:
    coverage = {"training": set(), "evidence": set(), "plugins": set(), "workflow": set()}
    if not isinstance(case, dict):
        errors.append(f"acceptance_cases[{index}] must be an object")
        return coverage

    case_id = case.get("id")
    if not isinstance(case_id, str) or not case_id.strip():
        errors.append(f"acceptance_cases[{index}].id is required")
        return coverage
    if case_id in seen_ids:
        errors.append(f"duplicate acceptance case id: {case_id}")
    seen_ids.add(case_id)

    validate_non_empty_string(case_id, "role", case.get("role"), errors)
    validate_non_empty_string(case_id, "user_task", case.get("user_task"), errors, min_length=12)
    validate_non_empty_string(case_id, "input_fixture", case.get("input_fixture"), errors)
    validate_non_empty_string(case_id, "owner_verification", case.get("owner_verification"), errors, min_length=12)

    training_ids = set(validate_non_empty_string_list(case_id, "training_requirements", case.get("training_requirements"), errors))
    unknown_training = sorted(training_ids - allowed_training_ids)
    if unknown_training:
        errors.append(f"{case_id}.training_requirements has unknown ids: {', '.join(unknown_training)}")
    coverage["training"].update(training_ids)

    plugin_ids = set(string_list(case.get("plugin_ids", [])))
    if not isinstance(case.get("plugin_ids", []), list) or len(plugin_ids) != len(case.get("plugin_ids", [])):
        errors.append(f"{case_id}.plugin_ids must be a list of strings")
    unknown_plugins = sorted(plugin_ids - allowed_plugin_ids)
    if unknown_plugins:
        errors.append(f"{case_id}.plugin_ids has unknown ids: {', '.join(unknown_plugins)}")
    coverage["plugins"].update(plugin_ids)

    workflow_intents = set(string_list(case.get("workflow_intents", [])))
    if not isinstance(case.get("workflow_intents", []), list) or len(workflow_intents) != len(case.get("workflow_intents", [])):
        errors.append(f"{case_id}.workflow_intents must be a list of strings")
    unknown_intents = sorted(workflow_intents - allowed_workflow_intents)
    if unknown_intents:
        errors.append(f"{case_id}.workflow_intents has unknown ids: {', '.join(unknown_intents)}")
    coverage["workflow"].update(workflow_intents)

    evidence_refs = set(validate_non_empty_string_list(case_id, "evidence_refs", case.get("evidence_refs"), errors))
    unknown_refs = sorted(evidence_refs - allowed_evidence_refs)
    if unknown_refs:
        errors.append(f"{case_id}.evidence_refs has unknown refs: {', '.join(unknown_refs)}")
    required_case_ref = f"acceptance_cases.{case_id}"
    if case_id in REQUIRED_CASE_IDS and required_case_ref not in evidence_refs:
        errors.append(f"{case_id}.evidence_refs must include {required_case_ref}")
    coverage["evidence"].update(evidence_refs)

    validate_non_empty_string_list(case_id, "expected_user_outcome", case.get("expected_user_outcome"), errors)
    validate_non_empty_string_list(case_id, "risk_controls", case.get("risk_controls"), errors)
    automated_checks = validate_non_empty_string_list(case_id, "automated_checks", case.get("automated_checks"), errors)
    if case_id == REMOTE_FINAL_GATE_CASE_ID:
        expected_and_risks = "\n".join(
            string_list(case.get("expected_user_outcome", []))
            + string_list(case.get("risk_controls", []))
            + [str(case.get("owner_verification", ""))]
            + automated_checks
        )
        missing_surface_terms = sorted(
            term for term in REMOTE_FINAL_REQUIRED_SURFACE_TERMS if term not in expected_and_risks
        )
        if missing_surface_terms:
            errors.append(
                f"{case_id} must document remote operational surface auth controls: "
                + ", ".join(missing_surface_terms)
            )
        missing_alignment_terms = sorted(
            term for term in REMOTE_FINAL_REQUIRED_ALIGNMENT_TERMS if term not in expected_and_risks
        )
        if missing_alignment_terms:
            errors.append(
                f"{case_id} must document remote evidence backend alignment: "
                + ", ".join(missing_alignment_terms)
            )
        missing_automated_checks = sorted(
            check for check in REMOTE_FINAL_REQUIRED_AUTOMATED_CHECKS if check not in automated_checks
        )
        if missing_automated_checks:
            errors.append(
                f"{case_id}.automated_checks missing required checks: "
                + ", ".join(missing_automated_checks)
            )
    return coverage


def validate_product_acceptance_matrix(
    matrix_path: Path = DEFAULT_MATRIX,
    *,
    training_alignment_path: Path = DEFAULT_TRAINING_ALIGNMENT,
    evidence_template_path: Path = DEFAULT_EVIDENCE_TEMPLATE,
    app_config_path: Path = DEFAULT_APP_CONFIG,
) -> list[str]:
    errors: list[str] = []
    matrix = load_json(matrix_path)
    training_alignment = load_json(training_alignment_path)
    evidence_template = load_json(evidence_template_path)
    app_config = load_json(app_config_path)

    if matrix.get("schema_version") != "zhifutong.product_acceptance_matrix.v1":
        errors.append("schema_version must be zhifutong.product_acceptance_matrix.v1")

    product = matrix.get("product")
    if not isinstance(product, dict):
        errors.append("product must be an object")
    else:
        if "智服通" not in str(product.get("name", "")):
            errors.append("product.name must identify 智服通")
        if not str(product.get("platform_url", "")).startswith("https://chat.dlut.edu.cn"):
            errors.append("product.platform_url must point to https://chat.dlut.edu.cn")
        validate_non_empty_string("product", "acceptance_goal", product.get("acceptance_goal"), errors, min_length=20)

    required_sources = {
        "training_alignment",
        "platform_evidence_template",
        "platform_app_config",
        "remote_smoke_doc",
        "final_product_gate_doc",
    }
    sources = matrix.get("sources")
    if not isinstance(sources, dict):
        errors.append("sources must be an object")
    else:
        missing_sources = sorted(required_sources - set(sources))
        if missing_sources:
            errors.append("sources missing keys: " + ", ".join(missing_sources))
        for key in sorted(required_sources & set(sources)):
            value = sources[key]
            if not isinstance(value, str) or not value.strip():
                errors.append(f"sources.{key} must be a repo-relative path")
                continue
            candidate = (REPO_ROOT / value).resolve()
            if not candidate.is_relative_to(REPO_ROOT.resolve()):
                errors.append(f"sources.{key} escapes repository: {value}")
            elif not candidate.is_file():
                errors.append(f"sources.{key} missing file: {value}")

    allowed_training_ids = training_requirement_ids(training_alignment)
    allowed_evidence_refs = evidence_refs_from_template(evidence_template)
    allowed_plugin_ids = app_plugin_ids(app_config)
    allowed_workflow_intents = app_workflow_intents(app_config)

    cases = matrix.get("acceptance_cases")
    if not isinstance(cases, list):
        errors.append("acceptance_cases must be a list")
        return errors

    seen_ids: set[str] = set()
    coverage = {"training": set(), "evidence": set(), "plugins": set(), "workflow": set()}
    for index, case in enumerate(cases):
        case_coverage = validate_case(
            case,
            index,
            seen_ids,
            allowed_training_ids,
            allowed_evidence_refs,
            allowed_plugin_ids,
            allowed_workflow_intents,
            errors,
        )
        for key, values in case_coverage.items():
            coverage[key].update(values)

    missing_cases = sorted(REQUIRED_CASE_IDS - seen_ids)
    unknown_cases = sorted(seen_ids - REQUIRED_CASE_IDS)
    if missing_cases:
        errors.append("missing required acceptance case ids: " + ", ".join(missing_cases))
    if unknown_cases:
        errors.append("unknown acceptance case ids: " + ", ".join(unknown_cases))

    missing_training = sorted(REQUIRED_TRAINING_REQUIREMENTS - coverage["training"])
    if missing_training:
        errors.append("acceptance matrix does not cover training requirements: " + ", ".join(missing_training))

    missing_evidence = sorted(REQUIRED_EVIDENCE_REFS - coverage["evidence"])
    if missing_evidence:
        errors.append("acceptance matrix does not cover evidence refs: " + ", ".join(missing_evidence))

    missing_plugins = sorted(allowed_plugin_ids - coverage["plugins"])
    if missing_plugins:
        errors.append("acceptance matrix does not cover app plugins: " + ", ".join(missing_plugins))

    missing_intents = sorted(allowed_workflow_intents - coverage["workflow"])
    if missing_intents:
        errors.append("acceptance matrix does not cover workflow intents: " + ", ".join(missing_intents))

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Zhifutong product acceptance matrix.")
    parser.add_argument("--matrix", type=Path, default=DEFAULT_MATRIX)
    parser.add_argument("--training-alignment", type=Path, default=DEFAULT_TRAINING_ALIGNMENT)
    parser.add_argument("--evidence-template", type=Path, default=DEFAULT_EVIDENCE_TEMPLATE)
    parser.add_argument("--app-config", type=Path, default=DEFAULT_APP_CONFIG)
    args = parser.parse_args()

    try:
        errors = validate_product_acceptance_matrix(
            args.matrix,
            training_alignment_path=args.training_alignment,
            evidence_template_path=args.evidence_template,
            app_config_path=args.app_config,
        )
    except Exception as exc:
        print(f"product acceptance matrix validation failed: {exc}", file=sys.stderr)
        return 1

    if errors:
        print("Product acceptance matrix validation failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    print("Product acceptance matrix validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
