#!/usr/bin/env python3
"""Validate a generated Zhifutong platform operator pack."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


DEFAULT_OPERATOR_PACK = Path("/tmp/zhifutong_platform_operator_pack")
MANIFEST_NAME = "OPERATOR_PACK_MANIFEST.json"
SCHEMA_VERSION = "zhifutong.platform_operator_pack.v1"
TASK_CHECKLIST_SCHEMA_VERSION = "zhifutong.platform_operator_task_checklist.v1"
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
    starter_commit = starter.get("agent", {}).get("repo_commit")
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
        "reports/remote_smoke.json",
        "validate_platform_evidence.py",
    ]
    for marker in required_markers:
        if marker not in text:
            findings.append(Finding(str(screenshot_manifest_relative), f"missing screenshot manifest marker: {marker}"))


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
    validate_task_checklist(operator_pack, manifest, findings)
    validate_evidence_starter(operator_pack, manifest, findings)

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
