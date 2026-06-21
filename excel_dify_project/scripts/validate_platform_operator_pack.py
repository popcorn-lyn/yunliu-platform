#!/usr/bin/env python3
"""Validate a generated Zhifutong platform operator pack."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


DEFAULT_OPERATOR_PACK = Path("/tmp/zhifutong_platform_operator_pack")
MANIFEST_NAME = "OPERATOR_PACK_MANIFEST.json"
SCHEMA_VERSION = "zhifutong.platform_operator_pack.v1"
TASK_CHECKLIST_SCHEMA_VERSION = "zhifutong.platform_operator_task_checklist.v1"
DEPLOYMENT_PROFILE_MATRIX_SCHEMA_VERSION = "zhifutong.deployment_profile_matrix.v1"
READINESS_ACTION_PLAN_SCHEMA_VERSION = "zhifutong.readiness_action_plan.v1"
TEXT_FILE_SUFFIXES = {".json", ".md", ".txt", ".yaml", ".yml"}
DOC_REFERENCE_PATTERN = re.compile(r"(?<![A-Za-z0-9_./-])(docs/[A-Za-z0-9_./-]+)")
OPTIONAL_DOC_REFERENCES = {
    "docs/OVERNIGHT_WORKLOG.md",
    "docs/UPGRADE_PLAN.md",
    "docs/policy_sources.json",
}
REQUIRED_TASK_IDS = {
    "copy_platform_app_profile",
    "configure_knowledge_base",
    "configure_platform_plugins",
    "configure_workflow_and_code_blocks",
    "lock_permissions_and_secrets",
    "run_remote_smoke",
    "fill_platform_evidence",
    "run_final_product_gate",
}
TASK_STATUSES = {"pending", "passed", "blocked"}
FINAL_GATE_TASK_ID = "run_final_product_gate"
OPERATOR_READY_STATUS = "ready_for_platform_operator_review"
REQUIRED_DEPLOYMENT_PROFILE_IDS = {"local", "public", "platform"}
ACTION_PLAN_STATUSES = {"manual_required", "blocked", "ready", "required", "recommended"}
REQUIRED_PENDING_ACTION_IDS = {
    "deploy_backend_https",
    "run_remote_smoke",
    "archive_remote_smoke",
    "run_final_readiness_and_gate",
}
FINAL_ACTION_ID = "run_final_readiness_and_gate"
REQUIRED_COPIED_FILES = {
    "docs/API_CONTRACT.md",
    "docs/ARCHITECTURE.md",
    "docs/COMPETITION_PACKAGE.md",
    "docs/ERROR_CODES.md",
    "docs/HANDOVER.md",
    "docs/PLATFORM_PLUGIN_SPEC.md",
    "docs/SECURITY_AUDIT.md",
    "docs/policy_sources.template.json",
    "docs/policy_sources.json",
    "docs/release_manifest.json",
    "docs/platform/openapi.json",
    "docs/platform/plugin_manifest.json",
    "excel_dify_project/scripts/sync_policies.py",
}
REMOTE_SMOKE_TASK_ID = "run_remote_smoke"
REMOTE_SMOKE_FINAL_STATUS_PATTERN = re.compile(r"overall_status=ready(?![A-Za-z0-9_])")
REMOTE_SMOKE_FORBIDDEN_STATUS_MARKER = "ready_with_warnings"
REMOTE_SMOKE_REQUIRED_SECURITY_MARKERS = (
    "operational_surfaces_require_token",
    "download_endpoint_requires_token",
    "download_endpoint_allows_token",
    "audit_events_requires_auditor",
    "notice_sensitive_redaction",
    "consult_sensitive_redaction",
    "/files",
    "/docs",
    "/redoc",
    "/openapi.json",
    "/download/",
    "/audit/events",
    "通知",
    "敏感",
    "401/403",
    "xlsx",
)
REMOTE_SMOKE_REQUIRED_ALIGNMENT_MARKERS = (
    "agent.backend_base_url",
    "base_url",
)
SENSITIVE_VALUE_PATTERNS = [
    re.compile(r"Bearer\s+[A-Za-z0-9._~+/=-]{12,}", re.IGNORECASE),
    re.compile(r"ZHIFUTONG_API_TOKEN\s*=\s*\S+", re.IGNORECASE),
    re.compile(r"ZHIFUTONG_IDENTITY_CONTEXT_SECRET\s*=\s*\S+", re.IGNORECASE),
    re.compile(r"X-Zhifutong-Identity-Signature\s*:\s*sha256=[a-f0-9]{32,}", re.IGNORECASE),
]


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


def load_json_file(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise RuntimeError(f"{path.name} is missing") from exc
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{path.name} is invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError(f"{path.name} must be a JSON object")
    return data


def evidence_id_sets(operator_pack: Path) -> tuple[set[str], set[str], set[str]]:
    template_path = operator_pack / "docs" / "platform" / "evidence_template.json"
    template = load_json_file(template_path)
    configuration_ids = {
        str(item.get("id"))
        for item in template.get("configuration_evidence", [])
        if isinstance(item, dict) and item.get("id")
    }
    acceptance_ids = {
        str(item.get("id"))
        for item in template.get("acceptance_cases", [])
        if isinstance(item, dict) and item.get("id")
    }
    security = template.get("security_confirmations", {})
    security_ids = set(security) if isinstance(security, dict) else set()
    return configuration_ids, acceptance_ids, security_ids


def validate_task_checklist(operator_pack: Path, manifest: dict[str, Any], findings: list[Finding]) -> None:
    generated = manifest.get("generated_files", {})
    if not isinstance(generated, dict):
        findings.append(Finding(MANIFEST_NAME, "generated_files must be an object"))
        return
    checklist_relative = generated.get("task_checklist")
    if not checklist_relative:
        findings.append(Finding(MANIFEST_NAME, "generated_files.task_checklist is required"))
        return
    checklist_markdown_relative = generated.get("task_checklist_markdown")
    if not checklist_markdown_relative:
        findings.append(Finding(MANIFEST_NAME, "generated_files.task_checklist_markdown is required"))
        return

    checklist_path = operator_pack / str(checklist_relative)
    try:
        checklist = load_json_file(checklist_path)
    except RuntimeError as exc:
        findings.append(Finding(str(checklist_relative), str(exc)))
        return

    if checklist.get("schema_version") != TASK_CHECKLIST_SCHEMA_VERSION:
        findings.append(
            Finding(str(checklist_relative), f"schema_version must be {TASK_CHECKLIST_SCHEMA_VERSION}")
        )
    if checklist.get("does_not_include_real_platform_screenshots") is not True:
        findings.append(Finding(str(checklist_relative), "does_not_include_real_platform_screenshots must be true"))

    tasks = checklist.get("tasks", [])
    if not isinstance(tasks, list):
        findings.append(Finding(str(checklist_relative), "tasks must be a list"))
        return

    try:
        configuration_ids, acceptance_ids, security_ids = evidence_id_sets(operator_pack)
    except RuntimeError as exc:
        findings.append(Finding("docs/platform/evidence_template.json", str(exc)))
        configuration_ids, acceptance_ids, security_ids = set(), set(), set()

    seen: set[str] = set()
    for index, task in enumerate(tasks):
        source = f"{checklist_relative}:tasks[{index}]"
        if not isinstance(task, dict):
            findings.append(Finding(source, "task must be an object"))
            continue
        task_id = str(task.get("id", "")).strip()
        if not task_id:
            findings.append(Finding(source, "id is required"))
            continue
        if task_id in seen:
            findings.append(Finding(source, f"duplicate task id: {task_id}"))
        seen.add(task_id)
        if task.get("required") is not True:
            findings.append(Finding(source, "required must be true for final delivery tasks"))
        if task.get("status") not in TASK_STATUSES:
            findings.append(Finding(source, "status must be pending, passed, or blocked"))
        for field in ("phase", "title", "owner", "next_action"):
            if not str(task.get(field, "")).strip():
                findings.append(Finding(source, f"{field} is required"))
        if task_id == FINAL_GATE_TASK_ID:
            checklist_status = str(checklist.get("overall_status", "")).strip()
            task_status = str(task.get("status", "")).strip()
            if checklist_status == OPERATOR_READY_STATUS and task_status != "pending":
                findings.append(Finding(source, "final gate task must be pending when prerequisites are ready"))
            elif checklist_status != OPERATOR_READY_STATUS and task_status != "blocked":
                findings.append(Finding(source, "final gate task must be blocked until evidence and remote smoke are ready"))
        if task_id == REMOTE_SMOKE_TASK_ID:
            task_text = json.dumps(task, ensure_ascii=False)
            if not REMOTE_SMOKE_FINAL_STATUS_PATTERN.search(task_text):
                findings.append(Finding(source, "remote smoke task must require overall_status=ready"))
            if REMOTE_SMOKE_FORBIDDEN_STATUS_MARKER in task_text:
                findings.append(Finding(source, "remote smoke task must not allow ready_with_warnings"))
            missing_alignment_markers = [
                marker for marker in REMOTE_SMOKE_REQUIRED_ALIGNMENT_MARKERS if marker not in task_text
            ]
            if missing_alignment_markers:
                findings.append(
                    Finding(
                        source,
                        "remote smoke task missing backend alignment markers: "
                        + ", ".join(missing_alignment_markers),
                    )
                )
            missing_markers = [
                marker for marker in REMOTE_SMOKE_REQUIRED_SECURITY_MARKERS if marker not in task_text
            ]
            if missing_markers:
                findings.append(
                    Finding(
                        source,
                        "remote smoke task missing security markers: " + ", ".join(missing_markers),
                    )
                )

        for source_doc in task.get("source_docs", []):
            if not isinstance(source_doc, str) or not source_doc.strip():
                findings.append(Finding(source, "source_docs entries must be non-empty strings"))
                continue
            if source_doc.startswith("/"):
                findings.append(Finding(source, f"source_doc must be operator-pack relative: {source_doc}"))
                continue
            if not (operator_pack / source_doc).exists():
                findings.append(Finding(source, f"source_doc is not included in operator pack: {source_doc}"))

        evidence = task.get("evidence", {})
        if not isinstance(evidence, dict):
            findings.append(Finding(source, "evidence must be an object"))
            continue
        for key, known_ids in (
            ("configuration_ids", configuration_ids),
            ("acceptance_case_ids", acceptance_ids),
            ("security_confirmation_ids", security_ids),
        ):
            values = evidence.get(key, [])
            if not isinstance(values, list):
                findings.append(Finding(source, f"evidence.{key} must be a list"))
                continue
            unknown = sorted(str(value) for value in values if str(value) not in known_ids)
            if unknown:
                findings.append(Finding(source, f"evidence.{key} references unknown ids: {', '.join(unknown)}"))

    missing = sorted(REQUIRED_TASK_IDS - seen)
    extra = sorted(seen - REQUIRED_TASK_IDS)
    if missing:
        findings.append(Finding(str(checklist_relative), "task checklist missing required ids: " + ", ".join(missing)))
    if extra:
        findings.append(Finding(str(checklist_relative), "task checklist contains unknown ids: " + ", ".join(extra)))

    markdown_path = operator_pack / str(checklist_markdown_relative)
    try:
        markdown_text = markdown_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        findings.append(Finding(str(checklist_markdown_relative), "task checklist markdown is missing"))
        return
    if "# 智服通平台操作任务清单" not in markdown_text:
        findings.append(Finding(str(checklist_markdown_relative), "task checklist markdown title is missing"))
    for task_id in sorted(REQUIRED_TASK_IDS):
        if task_id not in markdown_text:
            findings.append(Finding(str(checklist_markdown_relative), f"task id missing from markdown: {task_id}"))
    missing_remote_markers = [
        marker for marker in REMOTE_SMOKE_REQUIRED_SECURITY_MARKERS if marker not in markdown_text
    ]
    if not REMOTE_SMOKE_FINAL_STATUS_PATTERN.search(markdown_text):
        findings.append(Finding(str(checklist_markdown_relative), "remote smoke markdown must require overall_status=ready"))
    if REMOTE_SMOKE_FORBIDDEN_STATUS_MARKER in markdown_text:
        findings.append(Finding(str(checklist_markdown_relative), "remote smoke markdown must not allow ready_with_warnings"))
    missing_alignment_markers = [
        marker for marker in REMOTE_SMOKE_REQUIRED_ALIGNMENT_MARKERS if marker not in markdown_text
    ]
    if missing_alignment_markers:
        findings.append(
            Finding(
                str(checklist_markdown_relative),
                "remote smoke backend alignment markers missing from markdown: "
                + ", ".join(missing_alignment_markers),
            )
        )
    if missing_remote_markers:
        findings.append(
            Finding(
                str(checklist_markdown_relative),
                "remote smoke security markers missing from markdown: " + ", ".join(missing_remote_markers),
            )
        )


def validate_evidence_starter(operator_pack: Path, manifest: dict[str, Any], findings: list[Finding]) -> None:
    generated = manifest.get("generated_files", {})
    if not isinstance(generated, dict):
        return
    starter_relative = generated.get("evidence_starter")
    screenshot_manifest_relative = generated.get("evidence_screenshot_manifest")
    if not starter_relative:
        findings.append(Finding(MANIFEST_NAME, "generated_files.evidence_starter is required"))
        return
    if not screenshot_manifest_relative:
        findings.append(Finding(MANIFEST_NAME, "generated_files.evidence_screenshot_manifest is required"))
        return

    starter_path = operator_pack / str(starter_relative)
    try:
        starter = load_json_file(starter_path)
    except RuntimeError as exc:
        findings.append(Finding(str(starter_relative), str(exc)))
        return

    if starter.get("schema_version") != "1.0":
        findings.append(Finding(str(starter_relative), "schema_version must be 1.0"))
    agent = starter.get("agent", {})
    if not isinstance(agent, dict):
        findings.append(Finding(str(starter_relative), "agent must be an object"))
        agent = {}
    if "backend_base_url" not in agent:
        findings.append(Finding(str(starter_relative), "agent.backend_base_url is required"))
    elif str(agent.get("backend_base_url", "")).strip():
        findings.append(Finding(str(starter_relative), "agent.backend_base_url must start empty in the operator starter"))
    starter_commit = agent.get("repo_commit")
    if starter_commit != manifest.get("git_commit"):
        findings.append(Finding(str(starter_relative), "agent.repo_commit must match operator pack git_commit"))

    for section_name in ("configuration_evidence", "acceptance_cases"):
        for index, item in enumerate(starter.get(section_name, [])):
            if not isinstance(item, dict):
                findings.append(Finding(str(starter_relative), f"{section_name}[{index}] must be an object"))
                continue
            if item.get("status") != "pending":
                findings.append(Finding(str(starter_relative), f"{section_name}.{item.get('id', index)} status must be pending"))

    security = starter.get("security_confirmations", {})
    if not isinstance(security, dict) or not security:
        findings.append(Finding(str(starter_relative), "security_confirmations must be a non-empty object"))
    elif any(value is not False for value in security.values()):
        findings.append(Finding(str(starter_relative), "security_confirmations must all start as false"))

    screenshot_manifest_path = operator_pack / str(screenshot_manifest_relative)
    try:
        text = screenshot_manifest_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        findings.append(Finding(str(screenshot_manifest_relative), "evidence screenshot manifest is missing"))
        return
    required_markers = [
        "# 智服通平台证据截图清单",
        "screenshots/01_agent_home.png",
        "agent.backend_base_url",
        "reports/remote_smoke.json",
        "validate_platform_evidence.py",
    ]
    for marker in required_markers:
        if marker not in text:
            findings.append(Finding(str(screenshot_manifest_relative), f"missing screenshot manifest marker: {marker}"))


def contains_sensitive_value(text: str) -> bool:
    return any(pattern.search(text) for pattern in SENSITIVE_VALUE_PATTERNS)


def normalize_doc_reference(reference: str) -> str:
    return reference.rstrip(".,，。；;:：)）]】'\"`")


def validate_pack_doc_references(operator_pack: Path, findings: list[Finding]) -> None:
    for path in sorted(operator_pack.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in TEXT_FILE_SUFFIXES:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        source = str(path.relative_to(operator_pack))
        for match in DOC_REFERENCE_PATTERN.finditer(text):
            reference = normalize_doc_reference(match.group(1))
            if not Path(reference).suffix:
                continue
            if reference in OPTIONAL_DOC_REFERENCES:
                continue
            if not (operator_pack / reference).exists():
                findings.append(Finding(source, f"doc reference missing from operator pack: {reference}"))


def validate_deployment_profile_matrix(
    operator_pack: Path,
    manifest: dict[str, Any],
    findings: list[Finding],
) -> None:
    generated = manifest.get("generated_files", {})
    if not isinstance(generated, dict):
        findings.append(Finding(MANIFEST_NAME, "generated_files must be an object"))
        return
    matrix_relative = generated.get("deployment_profile_matrix")
    matrix_markdown_relative = generated.get("deployment_profile_matrix_markdown")
    if not matrix_relative:
        findings.append(Finding(MANIFEST_NAME, "generated_files.deployment_profile_matrix is required"))
        return
    if not matrix_markdown_relative:
        findings.append(Finding(MANIFEST_NAME, "generated_files.deployment_profile_matrix_markdown is required"))
        return

    matrix_path = operator_pack / str(matrix_relative)
    try:
        matrix = load_json_file(matrix_path)
    except RuntimeError as exc:
        findings.append(Finding(str(matrix_relative), str(exc)))
        return

    serialized_matrix = json.dumps(matrix, ensure_ascii=False)
    if contains_sensitive_value(serialized_matrix):
        findings.append(Finding(str(matrix_relative), "deployment profile matrix contains a sensitive value pattern"))

    if matrix.get("schema_version") != DEPLOYMENT_PROFILE_MATRIX_SCHEMA_VERSION:
        findings.append(
            Finding(str(matrix_relative), f"schema_version must be {DEPLOYMENT_PROFILE_MATRIX_SCHEMA_VERSION}")
        )
    if matrix.get("does_not_include_secret_values") is not True:
        findings.append(Finding(str(matrix_relative), "does_not_include_secret_values must be true"))
    if matrix.get("selected_profile") not in REQUIRED_DEPLOYMENT_PROFILE_IDS:
        findings.append(Finding(str(matrix_relative), "selected_profile must be local, public, or platform"))
    if not str(matrix.get("selected_profile_status", "")).strip():
        findings.append(Finding(str(matrix_relative), "selected_profile_status is required"))
    expected_audit_report = str(generated.get("deployment_config_audit", "")).strip()
    selected_audit_report = str(matrix.get("selected_audit_report", "")).strip()
    if not selected_audit_report:
        findings.append(Finding(str(matrix_relative), "selected_audit_report is required"))
    elif selected_audit_report != expected_audit_report:
        findings.append(Finding(str(matrix_relative), "selected_audit_report must match generated deployment_config_audit"))

    profiles = matrix.get("profiles", [])
    if not isinstance(profiles, list):
        findings.append(Finding(str(matrix_relative), "profiles must be a list"))
        return

    seen: set[str] = set()
    for index, profile in enumerate(profiles):
        source = f"{matrix_relative}:profiles[{index}]"
        if not isinstance(profile, dict):
            findings.append(Finding(source, "profile must be an object"))
            continue
        profile_id = str(profile.get("id", "")).strip()
        if not profile_id:
            findings.append(Finding(source, "id is required"))
            continue
        if profile_id in seen:
            findings.append(Finding(source, f"duplicate profile id: {profile_id}"))
        seen.add(profile_id)
        if profile_id not in REQUIRED_DEPLOYMENT_PROFILE_IDS:
            findings.append(Finding(source, f"unknown profile id: {profile_id}"))
        command = str(profile.get("recommended_command", "")).strip()
        if "audit_deployment_config.py" not in command or f"--profile {profile_id}" not in command:
            findings.append(Finding(source, "recommended_command must run audit_deployment_config.py for this profile"))
        for field in ("label", "purpose", "required_before", "pass_condition"):
            if not str(profile.get(field, "")).strip():
                findings.append(Finding(source, f"{field} is required"))
        for field in ("must_fix_before_use", "audit_focus"):
            values = profile.get(field, [])
            if not isinstance(values, list) or not values:
                findings.append(Finding(source, f"{field} must be a non-empty list"))

    missing = sorted(REQUIRED_DEPLOYMENT_PROFILE_IDS - seen)
    extra = sorted(seen - REQUIRED_DEPLOYMENT_PROFILE_IDS)
    if missing:
        findings.append(Finding(str(matrix_relative), "deployment profiles missing required ids: " + ", ".join(missing)))
    if extra:
        findings.append(Finding(str(matrix_relative), "deployment profiles contain unknown ids: " + ", ".join(extra)))

    markdown_path = operator_pack / str(matrix_markdown_relative)
    try:
        markdown_text = markdown_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        findings.append(Finding(str(matrix_markdown_relative), "deployment profile matrix markdown is missing"))
        return
    if contains_sensitive_value(markdown_text):
        findings.append(
            Finding(str(matrix_markdown_relative), "deployment profile matrix markdown contains a sensitive value pattern")
        )
    if "# 部署配置 Profile 矩阵" not in markdown_text:
        findings.append(Finding(str(matrix_markdown_relative), "deployment profile matrix markdown title is missing"))
    for profile_id in sorted(REQUIRED_DEPLOYMENT_PROFILE_IDS):
        if profile_id not in markdown_text:
            findings.append(Finding(str(matrix_markdown_relative), f"profile id missing from markdown: {profile_id}"))


def validate_readiness_action_plan(
    operator_pack: Path,
    manifest: dict[str, Any],
    findings: list[Finding],
) -> None:
    generated = manifest.get("generated_files", {})
    if not isinstance(generated, dict):
        findings.append(Finding(MANIFEST_NAME, "generated_files must be an object"))
        return
    plan_relative = generated.get("readiness_action_plan")
    plan_markdown_relative = generated.get("readiness_action_plan_markdown")
    if not plan_relative:
        findings.append(Finding(MANIFEST_NAME, "generated_files.readiness_action_plan is required"))
        return
    if not plan_markdown_relative:
        findings.append(Finding(MANIFEST_NAME, "generated_files.readiness_action_plan_markdown is required"))
        return

    plan_path = operator_pack / str(plan_relative)
    try:
        plan = load_json_file(plan_path)
    except RuntimeError as exc:
        findings.append(Finding(str(plan_relative), str(exc)))
        return

    serialized_plan = json.dumps(plan, ensure_ascii=False)
    if contains_sensitive_value(serialized_plan) or "api_token=" in serialized_plan.lower():
        findings.append(Finding(str(plan_relative), "readiness action plan contains a sensitive value pattern"))

    if plan.get("schema_version") != READINESS_ACTION_PLAN_SCHEMA_VERSION:
        findings.append(Finding(str(plan_relative), f"schema_version must be {READINESS_ACTION_PLAN_SCHEMA_VERSION}"))
    if plan.get("does_not_include_secret_values") is not True:
        findings.append(Finding(str(plan_relative), "does_not_include_secret_values must be true"))
    if not str(plan.get("readiness_overall_status", "")).strip():
        findings.append(Finding(str(plan_relative), "readiness_overall_status is required"))
    if not str(plan.get("evidence", "")).strip():
        findings.append(Finding(str(plan_relative), "evidence is required"))
    if not str(plan.get("remote_smoke", "")).strip():
        findings.append(Finding(str(plan_relative), "remote_smoke is required"))

    actions = plan.get("next_actions", [])
    if not isinstance(actions, list) or not actions:
        findings.append(Finding(str(plan_relative), "next_actions must be a non-empty list"))
        actions = []

    seen: set[str] = set()
    for index, action in enumerate(actions):
        source = f"{plan_relative}:next_actions[{index}]"
        if not isinstance(action, dict):
            findings.append(Finding(source, "action must be an object"))
            continue
        action_id = str(action.get("id", "")).strip()
        if not action_id:
            findings.append(Finding(source, "id is required"))
            continue
        if action_id in seen:
            findings.append(Finding(source, f"duplicate action id: {action_id}"))
        seen.add(action_id)
        if action.get("status") not in ACTION_PLAN_STATUSES:
            findings.append(Finding(source, "status is not a recognized readiness action status"))
        for field in ("title", "owner", "summary"):
            if not str(action.get(field, "")).strip():
                findings.append(Finding(source, f"{field} is required"))
        for field in ("commands", "evidence_outputs", "blocked_by"):
            if not isinstance(action.get(field, []), list):
                findings.append(Finding(source, f"{field} must be a list"))

    if plan.get("readiness_overall_status") == "repo_ready_platform_pending":
        missing = sorted(REQUIRED_PENDING_ACTION_IDS - seen)
        if missing:
            findings.append(Finding(str(plan_relative), "pending action plan missing required ids: " + ", ".join(missing)))
        final_actions = [action for action in actions if isinstance(action, dict) and action.get("id") == FINAL_ACTION_ID]
        if final_actions:
            blocked_by = set(str(item) for item in final_actions[0].get("blocked_by", []))
            if "archive_remote_smoke" not in blocked_by:
                findings.append(Finding(str(plan_relative), "final readiness action must be blocked by archive_remote_smoke"))

    markdown_path = operator_pack / str(plan_markdown_relative)
    try:
        markdown_text = markdown_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        findings.append(Finding(str(plan_markdown_relative), "readiness action plan markdown is missing"))
        return
    if contains_sensitive_value(markdown_text) or "api_token=" in markdown_text.lower():
        findings.append(
            Finding(str(plan_markdown_relative), "readiness action plan markdown contains a sensitive value pattern")
        )
    if "# 平台上线行动清单" not in markdown_text:
        findings.append(Finding(str(plan_markdown_relative), "readiness action plan markdown title is missing"))
    for action_id in sorted(seen):
        if action_id not in markdown_text:
            findings.append(Finding(str(plan_markdown_relative), f"action id missing from markdown: {action_id}"))
    for marker in ("remote_platform_smoke.py", "record_remote_smoke_evidence.py", "platform_readiness.py", "final_product_gate.py"):
        if marker not in markdown_text:
            findings.append(Finding(str(plan_markdown_relative), f"action plan markdown missing command marker: {marker}"))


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
    copied_files = {str(path) for path in manifest.get("copied_files", []) if str(path).strip()}
    missing_copied_files = sorted(REQUIRED_COPIED_FILES - copied_files)
    if missing_copied_files:
        findings.append(Finding(MANIFEST_NAME, "copied_files missing required files: " + ", ".join(missing_copied_files)))
    validate_task_checklist(operator_pack, manifest, findings)
    validate_evidence_starter(operator_pack, manifest, findings)
    validate_deployment_profile_matrix(operator_pack, manifest, findings)
    validate_readiness_action_plan(operator_pack, manifest, findings)
    validate_pack_doc_references(operator_pack, findings)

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
