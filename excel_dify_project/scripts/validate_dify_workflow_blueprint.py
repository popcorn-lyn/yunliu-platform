#!/usr/bin/env python3
"""Validate the repository Dify workflow blueprint."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlparse


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
DEFAULT_BLUEPRINT = REPO_ROOT / "docs" / "dify" / "workflow_blueprint.json"

REQUIRED_APPS = {
    "employment_data_analysis_agent",
    "student_consultation_qa_assistant",
    "material_generation_assistant",
}
REQUIRED_GUARDS = {
    "guard_no_raw_student_data_to_llm",
    "guard_consult_blocked_redaction",
    "guard_consult_requires_sources",
    "guard_brief_number_integrity",
    "guard_notice_metadata_integrity",
}
REQUIRED_HUMAN_REVIEW_NODES = {
    "human_employment_data_review",
    "human_employment_publish_review",
    "human_consult_handoff",
    "human_material_publish_review",
}
REQUIRED_SYNTHETIC_CASES = {
    "employment_happy_path",
    "consult_not_found_handoff",
    "material_notice_review",
}
LOCALHOST_NAMES = {"127.0.0.1", "localhost", "::1"}
HTTP_NODE_CONTRACTS = {
    "http_excel_analyze": {
        "path": "/excel/analyze",
        "content_type": "multipart/form-data",
        "output_fields": {
            "status",
            "data_quality_score",
            "abnormal_data",
            "brief_text",
            "brief_quality_checks",
            "brief_data_sources",
            "llm_brief_prompt",
            "llm_brief_prompt_redaction",
            "download_url",
            "brief_download_url",
            "raw_detail_exported",
        },
    },
    "http_consult_ask": {
        "path": "/consult/ask",
        "content_type": "json",
        "output_fields": {
            "status",
            "retrieval_status",
            "answer",
            "sources_detail",
            "citations",
            "handoff_required",
            "redaction.action",
            "redaction.redacted_fields",
            "llm_prompt",
        },
    },
    "http_notice_generate": {
        "path": "/notice/generate",
        "content_type": "json",
        "output_fields": {
            "status",
            "notice_text",
            "notice_metadata.topic",
            "notice_metadata.audience",
            "notice_metadata.deadline",
            "notice_redaction",
            "publication_approval",
            "llm_prompt",
            "llm_prompt_redaction",
        },
    },
}


def load_blueprint(path: Path = DEFAULT_BLUEPRINT) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def ids_from(items: Iterable[dict[str, Any]], field: str = "id") -> set[str]:
    return {str(item.get(field, "")) for item in items if item.get(field)}


def node_by_id(blueprint: dict[str, Any]) -> dict[str, dict[str, Any]]:
    nodes = blueprint.get("nodes", [])
    if not isinstance(nodes, list):
        return {}
    return {str(node.get("id", "")): node for node in nodes if isinstance(node, dict) and node.get("id")}


def validate_unique_ids(collection_name: str, items: Any, errors: list[str]) -> None:
    if not isinstance(items, list):
        errors.append(f"{collection_name} must be a list")
        return
    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            errors.append(f"{collection_name}[{index}] must be an object")
            continue
        item_id = item.get("id")
        if not isinstance(item_id, str) or not item_id:
            errors.append(f"{collection_name}[{index}].id is required")
            continue
        if item_id in seen:
            errors.append(f"{collection_name} contains duplicate id: {item_id}")
        seen.add(item_id)


def validate_top_level_shape(blueprint: dict[str, Any], errors: list[str]) -> None:
    if blueprint.get("schema_version") != "phase5.workflow_blueprint.v1":
        errors.append("schema_version must be phase5.workflow_blueprint.v1")
    validate_unique_ids("apps", blueprint.get("apps"), errors)
    validate_unique_ids("guards", blueprint.get("guards"), errors)
    validate_unique_ids("nodes", blueprint.get("nodes"), errors)

    apps = blueprint.get("apps", [])
    app_ids = ids_from(apps if isinstance(apps, list) else [])
    missing_apps = REQUIRED_APPS - app_ids
    if missing_apps:
        errors.append("apps missing required ids: " + ", ".join(sorted(missing_apps)))

    guards = blueprint.get("guards", [])
    guard_ids = ids_from(guards if isinstance(guards, list) else [])
    missing_guards = REQUIRED_GUARDS - guard_ids
    if missing_guards:
        errors.append("guards missing required ids: " + ", ".join(sorted(missing_guards)))

    synthetic_cases = blueprint.get("synthetic_test_cases", [])
    case_ids = ids_from(synthetic_cases if isinstance(synthetic_cases, list) else [])
    missing_cases = REQUIRED_SYNTHETIC_CASES - case_ids
    if missing_cases:
        errors.append("synthetic_test_cases missing required ids: " + ", ".join(sorted(missing_cases)))


def validate_environment_variables(blueprint: dict[str, Any], errors: list[str]) -> None:
    environment = blueprint.get("variables", {}).get("environment", {})
    if not isinstance(environment, dict):
        errors.append("variables.environment must be an object")
        return
    api_base_url = environment.get("api_base_url")
    if not isinstance(api_base_url, dict):
        errors.append("variables.environment.api_base_url must be an object")
        return
    if api_base_url.get("type") != "string":
        errors.append("variables.environment.api_base_url.type must be string")
    default = str(api_base_url.get("default", "")).strip()
    if not default:
        errors.append("variables.environment.api_base_url.default is required")
        return
    parsed = urlparse(default)
    if parsed.scheme != "https" or not parsed.netloc:
        errors.append("variables.environment.api_base_url.default must be an HTTPS URL")
    if parsed.hostname in LOCALHOST_NAMES:
        errors.append("variables.environment.api_base_url.default must not point to localhost")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        errors.append(
            "variables.environment.api_base_url.default must not contain credentials, query strings, or fragments"
        )
    deployment_note = str(api_base_url.get("deployment_note", ""))
    if "agent.backend_base_url" not in deployment_note:
        errors.append("variables.environment.api_base_url.deployment_note must mention agent.backend_base_url")


def validate_references(blueprint: dict[str, Any], errors: list[str]) -> None:
    nodes = node_by_id(blueprint)
    node_ids = set(nodes)

    for app in blueprint.get("apps", []):
        app_id = app.get("id")
        entry_node = app.get("entry_node")
        if entry_node not in node_ids:
            errors.append(f"app {app_id} entry_node references unknown node: {entry_node}")
        for end_node in app.get("end_nodes", []):
            if end_node not in node_ids:
                errors.append(f"app {app_id} end_nodes references unknown node: {end_node}")

    for index, edge in enumerate(blueprint.get("edges", [])):
        if not isinstance(edge, dict):
            errors.append(f"edges[{index}] must be an object")
            continue
        source = edge.get("from")
        target = edge.get("to")
        if source not in node_ids:
            errors.append(f"edge {index} references unknown from node: {source}")
        if target not in node_ids:
            errors.append(f"edge {index} references unknown to node: {target}")

    for node in nodes.values():
        node_id = node["id"]
        for branch in node.get("branches", []):
            target = branch.get("to")
            if target not in node_ids:
                errors.append(f"{node_id} branch references unknown node: {target}")
        on_error = node.get("on_error")
        if on_error and on_error not in node_ids:
            errors.append(f"{node_id}.on_error references unknown node: {on_error}")

    for guard in blueprint.get("guards", []):
        guard_id = guard.get("id")
        for key in ("on_true", "on_false", "on_violation"):
            target = guard.get(key)
            if target and target not in node_ids:
                errors.append(f"guard {guard_id}.{key} references unknown node: {target}")


def path_from_url(url: str) -> str:
    marker = "${api_base_url}"
    if url.startswith(marker):
        return url.removeprefix(marker)
    return url


def validate_http_node(node_id: str, node: dict[str, Any], errors: list[str]) -> None:
    contract = HTTP_NODE_CONTRACTS[node_id]
    request = node.get("request", {})
    if node.get("type") != "http":
        errors.append(f"{node_id}.type must be http")
    if request.get("method") != "POST":
        errors.append(f"{node_id}.request.method must be POST")
    if path_from_url(str(request.get("url", ""))) != contract["path"]:
        errors.append(f"{node_id}.request.url must end with {contract['path']}")

    headers = request.get("headers", {})
    if not isinstance(headers, dict):
        errors.append(f"{node_id}.request.headers must be an object")
    elif "Bearer ${api_token}" not in str(headers.get("Authorization", "")):
        errors.append(f"{node_id}.request.headers.Authorization must use Bearer ${{api_token}}")

    if request.get("body_type") != contract["content_type"]:
        errors.append(f"{node_id}.request.body_type must be {contract['content_type']}")
    if contract["content_type"] == "json":
        content_type = str(headers.get("Content-Type", "")) if isinstance(headers, dict) else ""
        if content_type != "application/json":
            errors.append(f"{node_id}.request.headers.Content-Type must be application/json")

    timeout = request.get("timeout_seconds")
    if not isinstance(timeout, int) or timeout <= 0 or timeout > 180:
        errors.append(f"{node_id}.request.timeout_seconds must be an integer in 1..180")
    retry = request.get("retry", {})
    if not isinstance(retry, dict):
        errors.append(f"{node_id}.request.retry must be configured")
    else:
        if not isinstance(retry.get("max_attempts"), int) or retry.get("max_attempts") < 1:
            errors.append(f"{node_id}.request.retry.max_attempts must be at least 1")
        retry_on = set(retry.get("retry_on", []))
        if not {"timeout", "5xx"} <= retry_on:
            errors.append(f"{node_id}.request.retry.retry_on must include timeout and 5xx")

    output_map = node.get("output_map", {})
    if not isinstance(output_map, dict):
        errors.append(f"{node_id}.output_map must be an object")
    else:
        missing_outputs = set(contract["output_fields"]) - set(output_map)
        if missing_outputs:
            errors.append(f"{node_id}.output_map missing required API fields: {', '.join(sorted(missing_outputs))}")

    if node.get("on_error") != "fail_api_unavailable":
        errors.append(f"{node_id}.on_error must be fail_api_unavailable")


def validate_http_nodes(blueprint: dict[str, Any], errors: list[str]) -> None:
    nodes = node_by_id(blueprint)
    missing_nodes = set(HTTP_NODE_CONTRACTS) - set(nodes)
    if missing_nodes:
        errors.append("nodes missing required HTTP nodes: " + ", ".join(sorted(missing_nodes)))
    for node_id in sorted(set(HTTP_NODE_CONTRACTS) & set(nodes)):
        validate_http_node(node_id, nodes[node_id], errors)


def input_field_name(value: str) -> str:
    return value.split(".")[-1]


def validate_llm_safety(blueprint: dict[str, Any], errors: list[str]) -> None:
    guards = {guard.get("id"): guard for guard in blueprint.get("guards", []) if isinstance(guard, dict)}
    guard = guards.get("guard_no_raw_student_data_to_llm")
    if not guard:
        return
    if guard.get("scope") != "all_llm_nodes":
        errors.append("guard_no_raw_student_data_to_llm.scope must be all_llm_nodes")
    blocked_fields = set(guard.get("blocked_fields", []))
    required_blocked = {"student_name", "student_id", "id_card", "phone", "email", "raw_excel_rows"}
    missing_blocked = required_blocked - blocked_fields
    if missing_blocked:
        errors.append("guard_no_raw_student_data_to_llm.blocked_fields missing: " + ", ".join(sorted(missing_blocked)))

    for node in node_by_id(blueprint).values():
        if node.get("type") != "llm":
            continue
        inputs = [str(item) for item in node.get("inputs", [])]
        direct_leaks = sorted(field for field in inputs if input_field_name(field) in blocked_fields)
        if direct_leaks:
            errors.append(f"{node['id']} passes blocked fields to LLM: {', '.join(direct_leaks)}")
        constraints = " ".join(str(item) for item in node.get("system_constraints", []))
        if "Only use provided" not in constraints and "Only answer from" not in constraints:
            errors.append(f"{node['id']} must constrain the LLM to provided fields or cited answer content")
        if "Do not" not in constraints:
            errors.append(f"{node['id']} must include explicit do-not constraints")


def branch_conditions(node: dict[str, Any]) -> list[str]:
    return [str(branch.get("when", "")) for branch in node.get("branches", [])]


def validate_publication_and_human_review(blueprint: dict[str, Any], errors: list[str]) -> None:
    nodes = node_by_id(blueprint)
    missing_reviews = REQUIRED_HUMAN_REVIEW_NODES - set(nodes)
    if missing_reviews:
        errors.append("nodes missing required human review nodes: " + ", ".join(sorted(missing_reviews)))

    for node_id in sorted(REQUIRED_HUMAN_REVIEW_NODES & set(nodes)):
        node = nodes[node_id]
        if node.get("type") != "human_review":
            errors.append(f"{node_id}.type must be human_review")
        if not node.get("review_payload"):
            errors.append(f"{node_id}.review_payload must not be empty")

    notice_gate = nodes.get("cond_notice_metadata_gate", {})
    publish_block_conditions = [
        condition
        for condition in branch_conditions(notice_gate)
        if "publication_approval.publish_allowed == false" in condition
        or "notice_publication_approval.publish_allowed == false" in condition
    ]
    if not publish_block_conditions:
        errors.append("cond_notice_metadata_gate must block when publication_approval.publish_allowed == false")
    if not any(
        branch.get("to") == "human_material_publish_review" for branch in notice_gate.get("branches", [])
    ):
        errors.append("cond_notice_metadata_gate must route blocked publication approval to human_material_publish_review")

    material_review = nodes.get("human_material_publish_review", {})
    review_payload = set(material_review.get("review_payload", []))
    if "notice_publication_approval" not in review_payload:
        errors.append("human_material_publish_review.review_payload must include notice_publication_approval")

    material_end = nodes.get("end_material_result", {})
    outputs = set(material_end.get("outputs", []))
    if "notice_publication_approval.status" not in outputs:
        errors.append("end_material_result.outputs must expose notice_publication_approval.status")


def validate_synthetic_cases(blueprint: dict[str, Any], errors: list[str]) -> None:
    nodes = node_by_id(blueprint)
    for case in blueprint.get("synthetic_test_cases", []):
        case_id = case.get("id")
        expected_path = case.get("expected_path", [])
        if not isinstance(expected_path, list) or not expected_path:
            errors.append(f"synthetic_test_cases.{case_id}.expected_path must not be empty")
            continue
        unknown = [node_id for node_id in expected_path if node_id not in nodes]
        if unknown:
            errors.append(f"synthetic_test_cases.{case_id}.expected_path references unknown nodes: {', '.join(unknown)}")
        if case_id == "material_notice_review" and "human_material_publish_review" not in expected_path:
            errors.append("synthetic_test_cases.material_notice_review must cover human_material_publish_review")


def validate_blueprint(blueprint: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    validate_top_level_shape(blueprint, errors)
    validate_environment_variables(blueprint, errors)
    validate_references(blueprint, errors)
    validate_http_nodes(blueprint, errors)
    validate_llm_safety(blueprint, errors)
    validate_publication_and_human_review(blueprint, errors)
    validate_synthetic_cases(blueprint, errors)
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate the Zhifutong Dify workflow blueprint.")
    parser.add_argument("--blueprint", type=Path, default=DEFAULT_BLUEPRINT)
    args = parser.parse_args()

    try:
        errors = validate_blueprint(load_blueprint(args.blueprint))
    except Exception as exc:
        print(f"Dify workflow blueprint validation failed: {exc}", file=sys.stderr)
        return 1

    if errors:
        print("Dify workflow blueprint validation failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    print("Dify workflow blueprint validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
