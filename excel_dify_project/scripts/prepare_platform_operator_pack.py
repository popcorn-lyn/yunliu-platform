#!/usr/bin/env python3
"""Prepare a platform operator pack for configuring Zhifutong on DLUT Agent Platform."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
DEFAULT_OUTPUT_DIR = Path("/tmp/zhifutong_platform_operator_pack")
DEFAULT_EVIDENCE = REPO_ROOT / "platform_evidence" / "evidence.json"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.audit_deployment_config import build_audit_report, write_report as write_audit_report  # noqa: E402
from scripts.export_platform_setup_bundle import export_platform_setup_bundle  # noqa: E402
from scripts.init_platform_evidence import build_screenshot_manifest, load_template as load_evidence_template  # noqa: E402
from scripts.platform_evidence_report import build_gap_report, write_report as write_evidence_report  # noqa: E402
from scripts.platform_readiness import build_next_actions, overall_status as readiness_overall_status  # noqa: E402
from scripts.validate_training_alignment import validate_training_alignment  # noqa: E402


CORE_DOCS = [
    "docs/PROJECT_BRIEF.md",
    "docs/ARCHITECTURE.md",
    "docs/PLATFORM_AGENT_BUILD_GUIDE.md",
    "docs/PLATFORM_CONFIGURATION_CHECKLIST.md",
    "docs/PLATFORM_SETUP_PACKAGE.md",
    "docs/PLATFORM_OPERATOR_PACK.md",
    "docs/PLATFORM_ACCEPTANCE_EVIDENCE.md",
    "docs/PLATFORM_READINESS.md",
    "docs/PLATFORM_REMOTE_SMOKE.md",
    "docs/PLATFORM_IDENTITY_GATEWAY.md",
    "docs/PLATFORM_TRAINING_ALIGNMENT.md",
    "docs/PRODUCT_ACCEPTANCE_MATRIX.md",
    "docs/PLATFORM_PLUGIN_SPEC.md",
    "docs/API_CONTRACT.md",
    "docs/SECURITY_AUDIT.md",
    "docs/FINAL_DELIVERY_CHECKLIST.md",
    "docs/FINAL_PRODUCT_GATE.md",
    "docs/COMPETITION_PACKAGE.md",
    "docs/HANDOVER.md",
    "docs/ERROR_CODES.md",
    "docs/release_manifest.json",
    "docs/policy_sources.template.json",
    "docs/policy_sources.json",
    "docs/MATERIALS_REQUEST.md",
    "docs/PITCH_DECK_OUTLINE.md",
    "docs/DEMO_SCRIPT.md",
    "docs/DEFENSE_SCRIPT.md",
    "docs/DEPLOYMENT.md",
    "docs/SECURITY_BASELINE.md",
    "docs/KNOWLEDGE_BASE_SETUP.md",
    "docs/dify/WORKFLOW_BLUEPRINT.md",
    "docs/dify/API_VARIABLES.md",
    "docs/dify/workflow_blueprint.json",
    "excel_dify_project/scripts/sync_policies.py",
]

PLATFORM_FILES = [
    "docs/platform/app_config.json",
    "docs/platform/plugin_manifest.json",
    "docs/platform/openapi.json",
    "docs/platform/evidence_template.json",
    "docs/platform/identity_gateway_contract.json",
    "docs/platform/knowledge_base_manifest.json",
    "docs/platform/training_alignment.json",
    "docs/platform/product_acceptance_matrix.json",
    "docs/platform/code_blocks/extract_employment_summary.php",
    "docs/platform/code_blocks/normalize_notice_metadata.php",
    "docs/platform/code_blocks/decide_consult_handoff.php",
]

OPERATOR_TASK_CHECKLIST_SCHEMA = "zhifutong.platform_operator_task_checklist.v1"
DEPLOYMENT_PROFILE_MATRIX_SCHEMA = "zhifutong.deployment_profile_matrix.v1"
READINESS_ACTION_PLAN_SCHEMA = "zhifutong.readiness_action_plan.v1"
REMOTE_OPERATIONAL_SURFACE_CHECK_ID = "operational_surfaces_require_token"
REMOTE_OPERATIONAL_SURFACE_PATHS = ("/files", "/docs", "/redoc", "/openapi.json")
REMOTE_DOWNLOAD_CHECK_ID = "download_endpoint_requires_token"
REMOTE_DOWNLOAD_ACCESS_CHECK_ID = "download_endpoint_allows_token"
REMOTE_AUDIT_EVENTS_CHECK_ID = "audit_events_requires_auditor"
REMOTE_NOTICE_SENSITIVE_CHECK_ID = "notice_sensitive_redaction"
REMOTE_CONSULT_SENSITIVE_CHECK_ID = "consult_sensitive_redaction"
REQUIRED_OPERATOR_TASK_IDS = [
    "copy_platform_app_profile",
    "configure_knowledge_base",
    "configure_platform_plugins",
    "configure_workflow_and_code_blocks",
    "lock_permissions_and_secrets",
    "run_remote_smoke",
    "fill_platform_evidence",
    "run_final_product_gate",
]
DEPLOYMENT_PROFILE_IDS = ["local", "public", "platform"]


def git_short_sha() -> str:
    result = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=REPO_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return result.stdout.strip() if result.returncode == 0 else ""


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ensure_output_dir(output_dir: Path, *, force: bool) -> None:
    resolved = output_dir.expanduser().resolve()
    forbidden = {REPO_ROOT.resolve(), PROJECT_ROOT.resolve(), Path.home().resolve()}
    if resolved in forbidden:
        raise RuntimeError(f"refusing to use unsafe output directory: {resolved}")
    if output_dir.exists():
        if not force:
            raise FileExistsError(f"{output_dir} already exists; use --force to overwrite")
        if output_dir.is_file():
            output_dir.unlink()
        else:
            shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)


def copy_repo_file(relative_path: str, output_dir: Path) -> Path:
    source = REPO_ROOT / relative_path
    if not source.is_file():
        raise FileNotFoundError(f"operator pack source missing: {relative_path}")
    target = output_dir / relative_path
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
    return target


def relative_to_output(path: Path, output_dir: Path) -> str:
    return str(path.relative_to(output_dir))


def status_summary(evidence_report: dict[str, Any], deployment_report: dict[str, Any], training_errors: list[str]) -> str:
    if training_errors or deployment_report["overall_status"] == "failed":
        return "blocked"
    if evidence_report["overall_status"] == "ready" and deployment_report["overall_status"] == "ready":
        return "ready_for_platform_operator_review"
    return "operator_action_required"


def rows_by_id(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {str(row.get("id", "")): row for row in rows if row.get("id")}


def evidence_files_for(
    evidence_report: dict[str, Any],
    *,
    configuration_ids: list[str] | None = None,
    acceptance_case_ids: list[str] | None = None,
) -> list[str]:
    files: list[str] = []
    section_specs = [
        ("configuration_evidence", configuration_ids or []),
        ("acceptance_cases", acceptance_case_ids or []),
    ]
    for section_name, item_ids in section_specs:
        rows = rows_by_id(evidence_report.get(section_name, []))
        for item_id in item_ids:
            row = rows.get(item_id, {})
            files.extend(str(path) for path in row.get("evidence_files", []) if path)
    return sorted(set(files))


def task_status(
    evidence_report: dict[str, Any],
    *,
    configuration_ids: list[str] | None = None,
    acceptance_case_ids: list[str] | None = None,
    security_confirmation_ids: list[str] | None = None,
    deployment_report: dict[str, Any] | None = None,
) -> str:
    statuses: list[str] = []
    section_specs = [
        ("configuration_evidence", configuration_ids or []),
        ("acceptance_cases", acceptance_case_ids or []),
        ("security_confirmations", security_confirmation_ids or []),
    ]
    for section_name, item_ids in section_specs:
        rows = rows_by_id(evidence_report.get(section_name, []))
        for item_id in item_ids:
            row = rows.get(item_id)
            if not row:
                statuses.append("missing")
                continue
            statuses.append(str(row.get("status", "unknown")))
            if any(state != "存在" for state in row.get("file_states", [])):
                statuses.append("pending")
    if deployment_report is not None:
        statuses.append("passed" if deployment_report.get("overall_status") == "ready" else "pending")
    if not statuses:
        return "pending"
    if "blocked" in statuses:
        return "blocked"
    if set(statuses) <= {"passed"}:
        return "passed"
    return "pending"


def final_gate_task_status(
    evidence_report: dict[str, Any],
    deployment_report: dict[str, Any],
    training_errors: list[str],
) -> str:
    if training_errors:
        return "blocked"
    if evidence_report.get("overall_status") != "ready":
        return "blocked"
    if deployment_report.get("overall_status") != "ready":
        return "blocked"
    return "pending"


def render_operator_task_checklist(
    *,
    generated_at: str,
    commit: str,
    evidence_report: dict[str, Any],
    deployment_report: dict[str, Any],
    training_errors: list[str],
) -> dict[str, Any]:
    tasks = [
        {
            "id": "copy_platform_app_profile",
            "phase": "platform_configuration",
            "title": "复制智能体基础信息、系统提示词和推荐问题",
            "owner": "platform_operator",
            "required": True,
            "status": task_status(
                evidence_report,
                configuration_ids=["agent_home", "recommended_questions"],
                acceptance_case_ids=["product_scope_and_platform_entry"],
            ),
            "source_docs": [
                "generated/platform_setup_bundle.md",
                "docs/PLATFORM_CONFIGURATION_CHECKLIST.md",
            ],
            "evidence": {
                "configuration_ids": ["agent_home", "recommended_questions"],
                "acceptance_case_ids": ["product_scope_and_platform_entry"],
                "security_confirmation_ids": [],
                "evidence_files": evidence_files_for(
                    evidence_report,
                    configuration_ids=["agent_home", "recommended_questions"],
                    acceptance_case_ids=["product_scope_and_platform_entry"],
                ),
            },
            "commands": [],
            "next_action": "在平台创建智能体并截图首页、开场白和推荐问题。",
        },
        {
            "id": "configure_knowledge_base",
            "phase": "platform_configuration",
            "title": "配置知识库目录、资料版本和检索参数",
            "owner": "platform_operator",
            "required": True,
            "status": task_status(
                evidence_report,
                configuration_ids=["knowledge_base"],
                acceptance_case_ids=["knowledge_base_quality_review"],
                security_confirmation_ids=["knowledge_base_desensitized"],
            ),
            "source_docs": [
                "docs/KNOWLEDGE_BASE_SETUP.md",
                "docs/PLATFORM_CONFIGURATION_CHECKLIST.md",
            ],
            "evidence": {
                "configuration_ids": ["knowledge_base"],
                "acceptance_case_ids": ["knowledge_base_quality_review"],
                "security_confirmation_ids": ["knowledge_base_desensitized"],
                "evidence_files": evidence_files_for(
                    evidence_report,
                    configuration_ids=["knowledge_base"],
                    acceptance_case_ids=["knowledge_base_quality_review"],
                ),
            },
            "commands": [],
            "next_action": "上传脱敏资料，确认旧版和新版资料不混放，并截图知识库页面。",
        },
        {
            "id": "configure_platform_plugins",
            "phase": "platform_configuration",
            "title": "导入或手工配置三个平台插件/API 节点",
            "owner": "platform_operator",
            "required": True,
            "status": task_status(
                evidence_report,
                configuration_ids=["employment_plugin", "notice_plugin", "consult_plugin"],
            ),
            "source_docs": [
                "docs/PLATFORM_PLUGIN_SPEC.md",
                "docs/platform/openapi.json",
                "docs/platform/plugin_manifest.json",
            ],
            "evidence": {
                "configuration_ids": ["employment_plugin", "notice_plugin", "consult_plugin"],
                "acceptance_case_ids": [],
                "security_confirmation_ids": ["api_token_stored_as_secret"],
                "evidence_files": evidence_files_for(
                    evidence_report,
                    configuration_ids=["employment_plugin", "notice_plugin", "consult_plugin"],
                ),
            },
            "commands": [
                "./scripts/validate_platform_contract.py",
            ],
            "next_action": "确认三个插件字段和 OpenAPI/manifest 一致，API token 只保存在平台 Secret。",
        },
        {
            "id": "configure_workflow_and_code_blocks",
            "phase": "platform_configuration",
            "title": "配置工作流分支、代码块、发布审批和人工复核路径",
            "owner": "platform_operator",
            "required": True,
            "status": task_status(evidence_report, configuration_ids=["workflow_overview"]),
            "source_docs": [
                "docs/dify/WORKFLOW_BLUEPRINT.md",
                "docs/dify/workflow_blueprint.json",
                "docs/platform/code_blocks/",
            ],
            "evidence": {
                "configuration_ids": ["workflow_overview"],
                "acceptance_case_ids": [],
                "security_confirmation_ids": [],
                "evidence_files": evidence_files_for(evidence_report, configuration_ids=["workflow_overview"]),
            },
            "commands": [
                "./scripts/validate_dify_workflow_blueprint.py",
            ],
            "next_action": "按蓝图配置三条业务分支，并截图工作流总览和关键条件节点。",
        },
        {
            "id": "lock_permissions_and_secrets",
            "phase": "security_review",
            "title": "确认团队权限、平台 Secret、日志统计和演示数据边界",
            "owner": "security_reviewer",
            "required": True,
            "status": task_status(
                evidence_report,
                configuration_ids=["team_permissions", "question_logs_statistics"],
                acceptance_case_ids=[
                    "team_permission_boundary",
                    "sensitive_input_redaction",
                    "question_logs_statistics_review",
                ],
                security_confirmation_ids=[
                    "team_only_permissions",
                    "api_token_stored_as_secret",
                    "screenshots_redacted",
                    "sample_data_only",
                    "no_sensitive_logs",
                ],
            ),
            "source_docs": [
                "docs/SECURITY_BASELINE.md",
                "docs/PLATFORM_ACCEPTANCE_EVIDENCE.md",
            ],
            "evidence": {
                "configuration_ids": ["team_permissions", "question_logs_statistics"],
                "acceptance_case_ids": [
                    "team_permission_boundary",
                    "sensitive_input_redaction",
                    "question_logs_statistics_review",
                ],
                "security_confirmation_ids": [
                    "team_only_permissions",
                    "api_token_stored_as_secret",
                    "screenshots_redacted",
                    "sample_data_only",
                    "no_sensitive_logs",
                ],
                "evidence_files": evidence_files_for(
                    evidence_report,
                    configuration_ids=["team_permissions", "question_logs_statistics"],
                    acceptance_case_ids=[
                        "team_permission_boundary",
                        "sensitive_input_redaction",
                        "question_logs_statistics_review",
                    ],
                ),
            },
            "commands": [
                "./scripts/audit_deployment_config.py --profile public --env-file .env --output /tmp/zhifutong_deployment_config_audit.json",
            ],
            "next_action": "确认发布范围仅团队成员、问答日志和统计分析只展示脱敏摘要与聚合数据、截图已脱敏、演示只使用 sample_data。",
        },
        {
            "id": "run_remote_smoke",
            "phase": "remote_verification",
            "title": "对平台可访问 HTTPS 后端运行远程冒烟并归档报告",
            "owner": "deployment_operator",
            "required": True,
            "status": task_status(
                evidence_report,
                acceptance_case_ids=["remote_plugin_chain_and_final_gate"],
                deployment_report=deployment_report,
            ),
            "source_docs": [
                "docs/PLATFORM_REMOTE_SMOKE.md",
                "docs/DEPLOYMENT.md",
                "docs/PLATFORM_ACCEPTANCE_EVIDENCE.md",
            ],
            "evidence": {
                "configuration_ids": [],
                "acceptance_case_ids": ["remote_plugin_chain_and_final_gate"],
                "security_confirmation_ids": [],
                "evidence_files": evidence_files_for(
                    evidence_report,
                    acceptance_case_ids=["remote_plugin_chain_and_final_gate"],
                ),
            },
            "commands": [
                'export ZHIFUTONG_BACKEND_BASE_URL="<https-backend-url>"',
                './scripts/remote_platform_smoke.py --base-url "$ZHIFUTONG_BACKEND_BASE_URL" --token-env ZHIFUTONG_API_TOKEN --identity-secret-env ZHIFUTONG_IDENTITY_CONTEXT_SECRET --output /tmp/zhifutong_remote_smoke.json',
                "./scripts/record_remote_smoke_evidence.py --evidence ../platform_evidence/evidence.json --remote-smoke /tmp/zhifutong_remote_smoke.json --force",
            ],
            "next_action": (
                "远程报告必须为 overall_status=ready，报告 base_url 必须等于平台插件实际指向的 agent.backend_base_url，"
                "且证明 token 鉴权、受保护插件拒绝无 token 访问，"
                f"并通过 {REMOTE_OPERATIONAL_SURFACE_CHECK_ID}："
                + "、".join(REMOTE_OPERATIONAL_SURFACE_PATHS)
                + f" 无 token 访问返回 401/403，通过 {REMOTE_DOWNLOAD_CHECK_ID} 证明实际生成文件 /download/{{filename}} 无 token 访问返回 401/403，"
                + f"通过 {REMOTE_DOWNLOAD_ACCESS_CHECK_ID} 证明同一下载入口带 token 可返回 200 和有效 xlsx 文件，"
                + f"通过 {REMOTE_AUDIT_EVENTS_CHECK_ID} 证明 /audit/events 非审计身份返回 401/403、签名审计员仅读取脱敏明细，"
                + f"通过 {REMOTE_NOTICE_SENSITIVE_CHECK_ID} 证明通知敏感输入已脱敏且响应中无敏感原值，"
                + f"并通过 {REMOTE_CONSULT_SENSITIVE_CHECK_ID} 证明咨询敏感输入已脱敏且响应中无敏感原值。"
            ),
        },
        {
            "id": "fill_platform_evidence",
            "phase": "evidence_packaging",
            "title": "填写并校验 platform_evidence/evidence.json",
            "owner": "platform_operator",
            "required": True,
            "status": "passed" if evidence_report.get("overall_status") == "ready" else "pending",
            "source_docs": [
                "docs/PLATFORM_ACCEPTANCE_EVIDENCE.md",
                "generated/platform_evidence_gap_report.md",
            ],
            "evidence": {
                "configuration_ids": [],
                "acceptance_case_ids": [],
                "security_confirmation_ids": [],
                "evidence_files": ["platform_evidence/evidence.json"],
            },
            "commands": [
                "./scripts/platform_evidence_report.py --evidence ../platform_evidence/evidence.json --output /tmp/zhifutong_platform_evidence_gap_report.md --fail-on-incomplete",
                "./scripts/validate_platform_evidence.py ../platform_evidence/evidence.json",
            ],
            "next_action": "把 agent.backend_base_url 回填为平台插件实际指向的 HTTPS 后端地址，并与 reports/remote_smoke.json 的 base_url 保持一致；所有待补截图、用例状态和安全确认补齐后再进入最终闸门。",
        },
        {
            "id": "run_final_product_gate",
            "phase": "final_gate",
            "title": "运行最终产品闸门并生成可提交 release 包",
            "owner": "release_owner",
            "required": True,
            "status": final_gate_task_status(evidence_report, deployment_report, training_errors),
            "source_docs": [
                "docs/FINAL_PRODUCT_GATE.md",
                "docs/FINAL_DELIVERY_CHECKLIST.md",
            ],
            "evidence": {
                "configuration_ids": [],
                "acceptance_case_ids": ["remote_plugin_chain_and_final_gate"],
                "security_confirmation_ids": [],
                "evidence_files": [
                    "platform_evidence/evidence.json",
                    "platform_evidence/reports/remote_smoke.json",
                    "/tmp/zhifutong_final_product_gate.json",
                ],
            },
            "commands": [
                "./scripts/platform_readiness.py --evidence ../platform_evidence/evidence.json --remote-smoke ../platform_evidence/reports/remote_smoke.json --require-evidence --require-remote-smoke --require-clean --output /tmp/zhifutong_platform_readiness_final.json",
                "./scripts/final_product_gate.py --evidence ../platform_evidence/evidence.json --remote-smoke ../platform_evidence/reports/remote_smoke.json --gate-output /tmp/zhifutong_final_product_gate.json",
            ],
            "next_action": "只有 readiness 和 final_product_gate 均为 ready，才能把最终包作为交付物。",
        },
    ]
    return {
        "schema_version": OPERATOR_TASK_CHECKLIST_SCHEMA,
        "generated_at": generated_at,
        "git_commit": commit,
        "overall_status": status_summary(evidence_report, deployment_report, training_errors),
        "does_not_include_real_platform_screenshots": True,
        "tasks": tasks,
    }


def markdown_list(items: list[str], *, empty_text: str = "无") -> str:
    if not items:
        return f"- {empty_text}"
    return "\n".join(f"- `{item}`" for item in items)


def markdown_plain_list(items: list[str], *, empty_text: str = "无") -> str:
    if not items:
        return f"- {empty_text}"
    return "\n".join(f"- {item}" for item in items)


def readiness_check(check_id: str, label: str, status: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "id": check_id,
        "label": label,
        "status": status,
        "details": details or {},
    }


def readiness_section(section_id: str, label: str, checks: list[dict[str, Any]]) -> dict[str, Any]:
    statuses = {item["status"] for item in checks}
    if "fail" in statuses:
        status = "fail"
    elif "manual_required" in statuses:
        status = "manual_required"
    elif "warn" in statuses:
        status = "warn"
    else:
        status = "pass"
    return {"id": section_id, "label": label, "status": status, "checks": checks}


def action_plan_evidence_path(evidence: Path) -> Path:
    try:
        if evidence.expanduser().resolve() == DEFAULT_EVIDENCE.resolve():
            return Path("../platform_evidence/evidence.json")
    except OSError:
        pass
    return evidence


def remote_smoke_path_for_evidence(evidence: Path) -> Path:
    return evidence.parent / "reports" / "remote_smoke.json"


def render_readiness_action_plan(
    *,
    generated_at: str,
    commit: str,
    evidence: Path,
    evidence_report: dict[str, Any],
    deployment_report: dict[str, Any],
    training_errors: list[str],
) -> dict[str, Any]:
    release_checks: list[dict[str, Any]] = [
        readiness_check(
            "operator_pack_training_alignment",
            "培训要求对齐",
            "pass" if not training_errors else "fail",
            {"errors": training_errors},
        ),
        readiness_check(
            "operator_pack_deployment_audit",
            "部署配置审计",
            "fail" if deployment_report.get("overall_status") == "failed" else "pass",
            {"overall_status": deployment_report.get("overall_status")},
        ),
    ]
    evidence_status = "pass" if evidence_report.get("overall_status") == "ready" else "manual_required"
    sections = [
        readiness_section("release_safety", "发布安全", release_checks),
        readiness_section(
            "remote_platform_smoke",
            "远程平台冒烟",
            [
                readiness_check(
                    "remote_smoke_pending",
                    "真实部署地址远程冒烟待补齐",
                    "manual_required",
                    {"suggested_report": "/tmp/zhifutong_remote_smoke.json"},
                )
            ],
        ),
        readiness_section(
            "platform_evidence",
            "平台验收证据",
            [
                readiness_check(
                    "platform_evidence_ready" if evidence_status == "pass" else "platform_evidence_pending",
                    "真实平台证据包校验通过" if evidence_status == "pass" else "真实平台截图和端到端证据待补齐",
                    evidence_status,
                    {
                        "evidence": str(evidence),
                        "overall_status": evidence_report.get("overall_status"),
                    },
                )
            ],
        ),
    ]
    readiness_status = readiness_overall_status(sections)
    action_evidence = action_plan_evidence_path(evidence)
    remote_smoke = remote_smoke_path_for_evidence(action_evidence)
    return {
        "schema_version": READINESS_ACTION_PLAN_SCHEMA,
        "generated_at": generated_at,
        "git_commit": commit,
        "readiness_overall_status": readiness_status,
        "source": "operator_pack",
        "evidence": str(action_evidence),
        "remote_smoke": str(remote_smoke),
        "does_not_include_secret_values": True,
        "next_actions": build_next_actions(
            sections,
            readiness_status,
            evidence=action_evidence,
            remote_smoke=remote_smoke,
        ),
    }


def render_readiness_action_plan_markdown(plan: dict[str, Any]) -> str:
    sections = [
        "# 平台上线行动清单",
        "",
        f"- 生成时间：`{plan.get('generated_at', '')}`",
        f"- 仓库提交：`{plan.get('git_commit', '')}`",
        f"- readiness 状态：`{plan.get('readiness_overall_status', '')}`",
        f"- 证据文件：`{plan.get('evidence', '')}`",
        f"- 远程冒烟报告：`{plan.get('remote_smoke', '')}`",
        "",
        "本清单来自 `platform_readiness.py` 的 `next_actions`，用于把真实部署、远程冒烟、平台截图证据和最终闸门串成一条可执行路径。命令只引用环境变量名，不包含真实 token 或身份密钥。",
        "",
    ]
    for index, action in enumerate(plan.get("next_actions", []), start=1):
        sections.extend(
            [
                f"## {index}. {action.get('title', '')}",
                "",
                f"- 动作 ID：`{action.get('id', '')}`",
                f"- 状态：`{action.get('status', '')}`",
                f"- 负责人：`{action.get('owner', '')}`",
                f"- 摘要：{action.get('summary', '')}",
                "",
                "阻塞依赖：",
                markdown_list([str(item) for item in action.get("blocked_by", [])], empty_text="无"),
                "",
                "建议命令：",
                markdown_list([str(item) for item in action.get("commands", [])], empty_text="无命令"),
                "",
                "完成后应留下：",
                markdown_list([str(item) for item in action.get("evidence_outputs", [])], empty_text="无新增文件"),
                "",
            ]
        )
    return "\n".join(sections).rstrip() + "\n"


def render_operator_task_checklist_markdown(checklist: dict[str, Any]) -> str:
    status_labels = {
        "passed": "已完成",
        "pending": "待完成",
        "blocked": "受阻",
    }
    sections = [
        "# 智服通平台操作任务清单",
        "",
        f"- 生成时间：`{checklist.get('generated_at', '')}`",
        f"- 仓库提交：`{checklist.get('git_commit', '')}`",
        f"- 总体状态：`{checklist.get('overall_status', '')}`",
        "",
        "本清单用于真实配置 `https://chat.dlut.edu.cn/` 平台智能体。勾选只代表操作进度，最终仍以 `platform_evidence/evidence.json`、远程冒烟报告和最终产品闸门为准。",
        "",
    ]
    for index, task in enumerate(checklist.get("tasks", []), start=1):
        status = str(task.get("status", "pending"))
        checked = "x" if status == "passed" else " "
        evidence = task.get("evidence", {})
        sections.extend(
            [
                f"## {index}. {task.get('title', '')}",
                "",
                f"- [{checked}] 完成",
                f"- 任务 ID：`{task.get('id', '')}`",
                f"- 阶段：`{task.get('phase', '')}`",
                f"- 负责人：`{task.get('owner', '')}`",
                f"- 状态：`{status_labels.get(status, status)}`",
                f"- 下一步：{task.get('next_action', '')}",
                "",
                "来源材料：",
                markdown_list([str(item) for item in task.get("source_docs", [])]),
                "",
                "证据文件：",
                markdown_list([str(item) for item in evidence.get("evidence_files", [])], empty_text="该任务不直接新增文件"),
                "",
                "关联证据 ID：",
                markdown_list(
                    [
                        *[str(item) for item in evidence.get("configuration_ids", [])],
                        *[str(item) for item in evidence.get("acceptance_case_ids", [])],
                        *[str(item) for item in evidence.get("security_confirmation_ids", [])],
                    ],
                    empty_text="无直接证据 ID",
                ),
                "",
                "建议命令：",
                markdown_list([str(item) for item in task.get("commands", [])], empty_text="无命令"),
                "",
            ]
        )
    return "\n".join(sections).rstrip() + "\n"


def render_deployment_profile_matrix(
    *,
    generated_at: str,
    commit: str,
    selected_profile: str,
    deployment_report: dict[str, Any],
) -> dict[str, Any]:
    profiles = [
        {
            "id": "local",
            "label": "本地演示",
            "purpose": "仅用于本机开发、课堂演示和离线材料检查。",
            "required_before": "本地调试或不暴露公网的演示。",
            "recommended_command": (
                "./scripts/audit_deployment_config.py --profile local "
                "--output /tmp/zhifutong_deployment_config_audit.local.json"
            ),
            "pass_condition": "overall_status 为 ready 或 ready_with_warnings，且 warnings 已由负责人确认。",
            "must_fix_before_use": [
                "禁止把真实学生数据或真实 API token 写入仓库、README 或操作包。",
                "本地演示完成后清理 outputs 中的临时结果文件。",
            ],
            "audit_focus": [
                "api_token",
                "allowed_origins",
                "zhifutong_debug_errors",
                "zhifutong_export_raw_detail",
                "output_ttl_hours",
            ],
        },
        {
            "id": "public",
            "label": "公开演示",
            "purpose": "用于公开 HTTPS 域名、评审演示或校外可访问环境。",
            "required_before": "任何公开 URL、评审演示 URL 或非本机访问的后端。",
            "recommended_command": (
                "./scripts/audit_deployment_config.py --profile public --env-file .env "
                "--output /tmp/zhifutong_deployment_config_audit.public.json"
            ),
            "pass_condition": "overall_status 必须为 ready。",
            "must_fix_before_use": [
                "配置强随机 ZHIFUTONG_API_TOKEN，并仅通过环境变量或平台 Secret 注入。",
                "ZHIFUTONG_ALLOWED_ORIGINS 只能填写真实 HTTPS 来源，不能使用 *、localhost 或 127.0.0.1。",
                "关闭 ZHIFUTONG_DEBUG_ERRORS、ZHIFUTONG_EXPORT_RAW_DETAIL 和 ZHIFUTONG_ALLOW_HISTORICAL_OUTPUTS。",
                "开启审计日志并设置合理留存天数，限制上传大小和输出文件 TTL。",
            ],
            "audit_focus": [
                "api_token",
                "allowed_origins",
                "zhifutong_debug_errors",
                "zhifutong_export_raw_detail",
                "zhifutong_allow_historical_outputs",
                "audit_log_enabled",
                "output_ttl_hours",
            ],
        },
        {
            "id": "platform",
            "label": "大工平台上线",
            "purpose": "用于接入 https://chat.dlut.edu.cn/ 的正式平台配置和团队验收。",
            "required_before": "平台插件指向真实 HTTPS 后端、配置平台 Secret 和身份上下文时。",
            "recommended_command": (
                "./scripts/audit_deployment_config.py --profile platform --env-file .env "
                "--output /tmp/zhifutong_deployment_config_audit.platform.json"
            ),
            "pass_condition": "overall_status 必须为 ready，且证据包记录远程冒烟和平台截图。",
            "must_fix_before_use": [
                "配置强随机 ZHIFUTONG_API_TOKEN 和 ZHIFUTONG_IDENTITY_CONTEXT_SECRET。",
                "ZHIFUTONG_ALLOWED_ORIGINS 必须包含 https://chat.dlut.edu.cn，且 origin 不能带路径、query、fragment 或凭证。",
                "确认平台插件 token 仅保存在平台 Secret，不出现在截图、日志和文档中。",
                "仅在可信反向代理已清洗用户可控 header 后启用 ZHIFUTONG_TRUST_PROXY_HEADERS。",
                "完成 team_permissions、api_token_stored_as_secret、screenshots_redacted 等安全确认。",
            ],
            "audit_focus": [
                "api_token",
                "identity_context_secret",
                "allowed_origins",
                "trust_proxy_headers",
                "audit_log_enabled",
                "audit_retention_days",
            ],
        },
    ]
    return {
        "schema_version": DEPLOYMENT_PROFILE_MATRIX_SCHEMA,
        "generated_at": generated_at,
        "git_commit": commit,
        "selected_profile": selected_profile,
        "selected_profile_status": deployment_report.get("overall_status", "unknown"),
        "selected_audit_report": "generated/deployment_config_audit.json",
        "does_not_include_secret_values": True,
        "profiles": profiles,
    }


def render_deployment_profile_matrix_markdown(matrix: dict[str, Any]) -> str:
    sections = [
        "# 部署配置 Profile 矩阵",
        "",
        f"- 生成时间：`{matrix.get('generated_at', '')}`",
        f"- 仓库提交：`{matrix.get('git_commit', '')}`",
        f"- 当前审计 profile：`{matrix.get('selected_profile', '')}`",
        f"- 当前审计状态：`{matrix.get('selected_profile_status', '')}`",
        f"- 当前审计报告：`{matrix.get('selected_audit_report', '')}`",
        "",
        "公开演示或接入 `https://chat.dlut.edu.cn/` 前，必须使用对应 profile 重新运行部署配置审计。本文只列出环境变量名称和命令，不包含真实 token、身份密钥或平台截图。",
        "",
    ]
    for profile in matrix.get("profiles", []):
        sections.extend(
            [
                f"## {profile.get('id', '')} - {profile.get('label', '')}",
                "",
                f"- 用途：{profile.get('purpose', '')}",
                f"- 使用前提：{profile.get('required_before', '')}",
                f"- 通过条件：{profile.get('pass_condition', '')}",
                f"- 建议命令：`{profile.get('recommended_command', '')}`",
                "",
                "必须确认：",
                markdown_plain_list([str(item) for item in profile.get("must_fix_before_use", [])]),
                "",
                "重点审计项：",
                markdown_list([str(item) for item in profile.get("audit_focus", [])]),
                "",
            ]
        )
    return "\n".join(sections).rstrip() + "\n"


def write_evidence_starter(output_dir: Path, *, commit: str) -> dict[str, str]:
    starter_dir = output_dir / "generated" / "platform_evidence_starter"
    starter_dir.mkdir(parents=True, exist_ok=True)
    evidence_path = starter_dir / "evidence.json"
    screenshot_manifest_path = starter_dir / "screenshot_manifest.md"

    data = load_evidence_template()
    agent = data.setdefault("agent", {})
    agent["repo_commit"] = commit
    evidence_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    screenshot_manifest_path.write_text(
        build_screenshot_manifest(data, evidence_path),
        encoding="utf-8",
    )
    return {
        "evidence_starter": relative_to_output(evidence_path, output_dir),
        "evidence_screenshot_manifest": relative_to_output(screenshot_manifest_path, output_dir),
    }


def render_readme(
    *,
    generated_at: str,
    commit: str,
    output_dir: Path,
    generated_files: dict[str, str],
    copied_files: list[str],
    evidence_report: dict[str, Any],
    deployment_report: dict[str, Any],
    training_errors: list[str],
) -> str:
    overall_status = status_summary(evidence_report, deployment_report, training_errors)
    return "\n".join(
        [
            "# 智服通平台配置操作包",
            "",
            f"- 生成时间：`{generated_at}`",
            f"- 仓库提交：`{commit}`",
            f"- 操作包目录：`{output_dir}`",
            f"- 总体状态：`{overall_status}`",
            "",
            "本操作包用于在大工智能体平台配置“智服通学生服务中心智能体”。它不包含真实平台截图，不替代远程冒烟和平台证据校验。",
            "",
            "## 1. 先复制平台配置",
            "",
            f"- 单页复制包：`{generated_files['setup_bundle']}`",
            f"- 人工勾选任务清单：`{generated_files['task_checklist_markdown']}`",
            f"- 机器校验任务清单：`{generated_files['task_checklist']}`",
            "- 平台配置人员可从该文件复制智能体名称、描述、开场白、系统提示词、推荐问题、知识库参数、插件字段、工作流路由和 PHP 代码块。",
            f"- 上线行动清单：`{generated_files['readiness_action_plan_markdown']}`",
            f"- 机器可读行动清单：`{generated_files['readiness_action_plan']}`",
            "",
            "## 2. 再补真实平台证据",
            "",
            f"- 证据缺口报告：`{generated_files['evidence_gap_report']}`",
            f"- 证据包起始文件：`{generated_files['evidence_starter']}`",
            f"- 截图清单：`{generated_files['evidence_screenshot_manifest']}`",
            f"- 当前证据状态：`{evidence_report['overall_status']}`",
            "- 可先把起始文件复制为 `platform_evidence/evidence.json`，再在真实平台完成截图后回填状态和 notes。",
            "- 回填 `agent.backend_base_url` 时必须使用平台插件/API 节点实际指向的 HTTPS 后端地址，并确保它与远程冒烟报告 `base_url` 一致。",
            "",
            "## 3. 部署前检查环境变量",
            "",
            f"- 部署配置审计：`{generated_files['deployment_config_audit']}`",
            f"- 部署 profile 矩阵：`{generated_files['deployment_profile_matrix_markdown']}`",
            f"- 机器可读 profile 矩阵：`{generated_files['deployment_profile_matrix']}`",
            f"- 当前部署配置状态：`{deployment_report['overall_status']}`",
            "- 公开演示或平台上线前请按矩阵使用 `public` 或 `platform` profile 重新生成审计报告，且状态必须为 `ready`。",
            "- 需要平台或可信网关注入角色、学院范围和资源范围时，请同时按 `docs/PLATFORM_IDENTITY_GATEWAY.md` 和 `docs/platform/identity_gateway_contract.json` 配置签名身份上下文。",
            "",
            "## 4. 培训要求对齐",
            "",
            f"- 培训对齐状态：`{'pass' if not training_errors else 'fail'}`",
            "- 培训材料要求与仓库证据的映射见 `docs/PLATFORM_TRAINING_ALIGNMENT.md` 和 `docs/platform/training_alignment.json`。",
            "- 产品验收矩阵见 `docs/PRODUCT_ACCEPTANCE_MATRIX.md` 和 `docs/platform/product_acceptance_matrix.json`，用于把平台截图和端到端用例映射到业务任务。",
            "",
            "## 5. 完成后运行",
            "",
            (
                f"- 远程冒烟报告 `base_url` 必须等于证据包中的 `agent.backend_base_url`，并包含 `{REMOTE_OPERATIONAL_SURFACE_CHECK_ID}`，证明 "
                + "、".join(f"`{path}`" for path in REMOTE_OPERATIONAL_SURFACE_PATHS)
                + f" 无 token 访问返回 `401/403`；同时包含 `{REMOTE_DOWNLOAD_CHECK_ID}`，证明实际生成文件 `/download/{{filename}}` 无 token 访问返回 `401/403`。"
                + f"还必须包含 `{REMOTE_DOWNLOAD_ACCESS_CHECK_ID}`，证明同一下载入口带 token 可返回 `200` 和有效 `xlsx` 文件。"
            ),
            "",
            "```bash",
            "cd excel_dify_project",
            'export ZHIFUTONG_BACKEND_BASE_URL="<https-backend-url>"',
            './scripts/remote_platform_smoke.py --base-url "$ZHIFUTONG_BACKEND_BASE_URL" --token-env ZHIFUTONG_API_TOKEN --identity-secret-env ZHIFUTONG_IDENTITY_CONTEXT_SECRET --output /tmp/zhifutong_remote_smoke.json',
            "./scripts/record_remote_smoke_evidence.py --evidence ../platform_evidence/evidence.json --remote-smoke /tmp/zhifutong_remote_smoke.json --force",
            "./scripts/platform_evidence_report.py --evidence ../platform_evidence/evidence.json --output /tmp/zhifutong_platform_evidence_gap_report.md --fail-on-incomplete",
            "./scripts/platform_readiness.py --evidence ../platform_evidence/evidence.json --remote-smoke ../platform_evidence/reports/remote_smoke.json --require-evidence --require-remote-smoke --require-clean --output /tmp/zhifutong_platform_readiness_final.json",
            "./scripts/final_product_gate.py --evidence ../platform_evidence/evidence.json --remote-smoke ../platform_evidence/reports/remote_smoke.json --gate-output /tmp/zhifutong_final_product_gate.json",
            "```",
            "",
            "## 6. 随包文件",
            "",
            *[f"- `{path}`" for path in sorted(copied_files)],
            "",
        ]
    )


def write_manifest(
    *,
    output_dir: Path,
    generated_at: str,
    commit: str,
    generated_files: dict[str, str],
    copied_files: list[str],
    evidence_report: dict[str, Any],
    deployment_report: dict[str, Any],
    training_errors: list[str],
) -> Path:
    hash_paths = sorted(set([*generated_files.values(), *copied_files]) - {"OPERATOR_PACK_MANIFEST.json"})
    manifest = {
        "schema_version": "zhifutong.platform_operator_pack.v1",
        "generated_at": generated_at,
        "git_commit": commit,
        "overall_status": status_summary(evidence_report, deployment_report, training_errors),
        "generated_files": generated_files,
        "copied_files": sorted(copied_files),
        "evidence_gap_status": evidence_report["overall_status"],
        "deployment_config_status": deployment_report["overall_status"],
        "training_alignment_status": "pass" if not training_errors else "fail",
        "training_alignment_errors": training_errors,
        "does_not_include_real_platform_screenshots": True,
        "file_hashes": [
            {
                "path": relative_path,
                "sha256": file_sha256(output_dir / relative_path),
            }
            for relative_path in hash_paths
        ],
    }
    manifest_path = output_dir / "OPERATOR_PACK_MANIFEST.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest_path


def prepare_operator_pack(
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    *,
    evidence: Path = DEFAULT_EVIDENCE,
    deployment_profile: str = "local",
    env_file: Path | None = None,
    force: bool = False,
) -> dict[str, Any]:
    ensure_output_dir(output_dir, force=force)
    generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    commit = git_short_sha()

    setup_bundle_path = output_dir / "generated" / "platform_setup_bundle.md"
    export_platform_setup_bundle(output_path=setup_bundle_path)

    evidence_report = build_gap_report(evidence)
    evidence_report_path = output_dir / "generated" / "platform_evidence_gap_report.md"
    write_evidence_report(evidence_report, evidence_report_path)

    deployment_report = build_audit_report(profile=deployment_profile, env_file=env_file)
    deployment_report_path = output_dir / "generated" / "deployment_config_audit.json"
    write_audit_report(deployment_report, deployment_report_path)

    training_errors = validate_training_alignment()

    copied_files: list[str] = []
    for relative_path in [*CORE_DOCS, *PLATFORM_FILES]:
        target = copy_repo_file(relative_path, output_dir)
        copied_files.append(relative_to_output(target, output_dir))

    generated_files = {
        "setup_bundle": relative_to_output(setup_bundle_path, output_dir),
        "evidence_gap_report": relative_to_output(evidence_report_path, output_dir),
        "deployment_config_audit": relative_to_output(deployment_report_path, output_dir),
    }
    deployment_matrix = render_deployment_profile_matrix(
        generated_at=generated_at,
        commit=commit,
        selected_profile=deployment_profile,
        deployment_report=deployment_report,
    )
    deployment_matrix_path = output_dir / "generated" / "deployment_profile_matrix.json"
    deployment_matrix_path.write_text(
        json.dumps(deployment_matrix, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    generated_files["deployment_profile_matrix"] = relative_to_output(deployment_matrix_path, output_dir)
    deployment_matrix_md_path = output_dir / "generated" / "deployment_profile_matrix.md"
    deployment_matrix_md_path.write_text(
        render_deployment_profile_matrix_markdown(deployment_matrix),
        encoding="utf-8",
    )
    generated_files["deployment_profile_matrix_markdown"] = relative_to_output(
        deployment_matrix_md_path,
        output_dir,
    )
    task_checklist = render_operator_task_checklist(
        generated_at=generated_at,
        commit=commit,
        evidence_report=evidence_report,
        deployment_report=deployment_report,
        training_errors=training_errors,
    )
    task_checklist_path = output_dir / "generated" / "operator_task_checklist.json"
    task_checklist_path.write_text(
        json.dumps(task_checklist, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    generated_files["task_checklist"] = relative_to_output(task_checklist_path, output_dir)
    task_checklist_md_path = output_dir / "generated" / "operator_task_checklist.md"
    task_checklist_md_path.write_text(
        render_operator_task_checklist_markdown(task_checklist),
        encoding="utf-8",
    )
    generated_files["task_checklist_markdown"] = relative_to_output(task_checklist_md_path, output_dir)
    readiness_action_plan = render_readiness_action_plan(
        generated_at=generated_at,
        commit=commit,
        evidence=evidence,
        evidence_report=evidence_report,
        deployment_report=deployment_report,
        training_errors=training_errors,
    )
    readiness_action_plan_path = output_dir / "generated" / "readiness_action_plan.json"
    readiness_action_plan_path.write_text(
        json.dumps(readiness_action_plan, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    generated_files["readiness_action_plan"] = relative_to_output(readiness_action_plan_path, output_dir)
    readiness_action_plan_md_path = output_dir / "generated" / "readiness_action_plan.md"
    readiness_action_plan_md_path.write_text(
        render_readiness_action_plan_markdown(readiness_action_plan),
        encoding="utf-8",
    )
    generated_files["readiness_action_plan_markdown"] = relative_to_output(
        readiness_action_plan_md_path,
        output_dir,
    )
    generated_files.update(write_evidence_starter(output_dir, commit=commit))
    readme_path = output_dir / "README.md"
    readme_path.write_text(
        render_readme(
            generated_at=generated_at,
            commit=commit,
            output_dir=output_dir,
            generated_files=generated_files,
            copied_files=copied_files,
            evidence_report=evidence_report,
            deployment_report=deployment_report,
            training_errors=training_errors,
        ),
        encoding="utf-8",
    )
    generated_files["readme"] = relative_to_output(readme_path, output_dir)
    generated_files["manifest"] = "OPERATOR_PACK_MANIFEST.json"
    manifest_path = write_manifest(
        output_dir=output_dir,
        generated_at=generated_at,
        commit=commit,
        generated_files=generated_files,
        copied_files=copied_files,
        evidence_report=evidence_report,
        deployment_report=deployment_report,
        training_errors=training_errors,
    )

    return {
        "output_dir": str(output_dir),
        "manifest": str(manifest_path),
        "overall_status": status_summary(evidence_report, deployment_report, training_errors),
        "generated_files": generated_files,
        "copied_file_count": len(copied_files),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare a Zhifutong platform operator pack.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--evidence", type=Path, default=DEFAULT_EVIDENCE)
    parser.add_argument("--deployment-profile", choices=DEPLOYMENT_PROFILE_IDS, default="local")
    parser.add_argument("--env-file", type=Path, default=None)
    parser.add_argument("--force", action="store_true", help="Overwrite an existing output directory.")
    args = parser.parse_args()

    try:
        result = prepare_operator_pack(
            args.output_dir,
            evidence=args.evidence,
            deployment_profile=args.deployment_profile,
            env_file=args.env_file,
            force=args.force,
        )
    except Exception as exc:
        print(f"platform operator pack failed: {exc}", file=sys.stderr)
        return 1

    print(f"Platform operator pack written: {result['output_dir']}")
    print(f"Manifest: {result['manifest']}")
    print(f"Overall status: {result['overall_status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
