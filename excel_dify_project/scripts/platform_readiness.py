#!/usr/bin/env python3
"""Generate a platform product readiness report for Zhifutong."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

REQUIRED_DELIVERY_FILES = [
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
    "docs/platform/app_config.json",
    "docs/platform/plugin_manifest.json",
    "docs/platform/openapi.json",
    "docs/platform/evidence_template.json",
    "docs/platform/identity_gateway_contract.json",
    "docs/platform/knowledge_base_manifest.json",
    "docs/platform/training_alignment.json",
    "docs/platform/product_acceptance_matrix.json",
    "docs/dify/WORKFLOW_BLUEPRINT.md",
    "docs/dify/API_VARIABLES.md",
    "docs/dify/workflow_blueprint.json",
    "docs/FINAL_DELIVERY_CHECKLIST.md",
    "docs/SECURITY_BASELINE.md",
    "docs/DEPLOYMENT.md",
]

REQUIRED_PLUGIN_IDS = {"employment_analyze", "notice_generate", "consult_ask"}
REQUIRED_WORKFLOW_APPS = {
    "employment_data_analysis_agent",
    "student_consultation_qa_assistant",
    "material_generation_assistant",
}
DEFAULT_POLICY_SOURCES = REPO_ROOT / "docs" / "policy_sources.json"
DEFAULT_POLICY_TARGET_DIR = PROJECT_ROOT / "policies"


def run_git(args: list[str]) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=REPO_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if result.returncode != 0:
        return ""
    return result.stdout.strip()


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def reexec_with_project_venv() -> None:
    venv_python = PROJECT_ROOT / ".venv" / "bin" / "python"
    if not venv_python.is_file():
        return
    if Path(sys.prefix).resolve() == (PROJECT_ROOT / ".venv").resolve():
        return
    os.execv(str(venv_python), [str(venv_python), *sys.argv])


def check_item(
    item_id: str,
    label: str,
    status: str,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "id": item_id,
        "label": label,
        "status": status,
        "details": details or {},
    }


def section(section_id: str, label: str, checks: list[dict[str, Any]]) -> dict[str, Any]:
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


def check_delivery_materials() -> dict[str, Any]:
    checks = []
    for relative_path in REQUIRED_DELIVERY_FILES:
        path = REPO_ROOT / relative_path
        checks.append(
            check_item(
                relative_path.replace("/", "_"),
                relative_path,
                "pass" if path.is_file() else "fail",
                {"path": relative_path},
            )
        )
    return section("delivery_materials", "交付材料", checks)


def check_policy_sources(
    sources_path: Path = DEFAULT_POLICY_SOURCES,
    target_dir: Path = DEFAULT_POLICY_TARGET_DIR,
) -> dict[str, Any]:
    try:
        from scripts.sync_policies import build_sync_plan

        report = build_sync_plan(sources_path, target_dir)
        sources = report.get("sources") if isinstance(report.get("sources"), list) else []
        source_statuses = [
            str(item.get("status", "")).strip()
            for item in sources
            if isinstance(item, dict)
        ]
        overall_status = str(report.get("overall_status", "")).strip()
        passed = overall_status == "ready" and bool(sources) and "template_only" not in source_statuses
        return check_item(
            "policy_sources_ready",
            "真实政策来源 dry-run 可用",
            "pass" if passed else "fail",
            {
                "sources_file": str(sources_path),
                "overall_status": overall_status,
                "source_count": len(sources),
                "source_statuses": source_statuses,
                "findings": report.get("findings", []),
            },
        )
    except Exception as exc:
        return check_item("policy_sources_ready", "真实政策来源 dry-run 可用", "fail", {"error": str(exc)})


def check_platform_assets() -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    manifest_path = REPO_ROOT / "docs" / "platform" / "plugin_manifest.json"
    openapi_path = REPO_ROOT / "docs" / "platform" / "openapi.json"
    workflow_path = REPO_ROOT / "docs" / "dify" / "workflow_blueprint.json"
    evidence_template = REPO_ROOT / "docs" / "platform" / "evidence_template.json"
    app_config = REPO_ROOT / "docs" / "platform" / "app_config.json"

    try:
        from zhifutong.frontend_dist import validate_frontend_dist

        findings = validate_frontend_dist(PROJECT_ROOT / "frontend" / "dist")
        checks.append(
            check_item(
                "frontend_dist_valid",
                "Vue 工作台构建产物引用完整",
                "pass" if not findings else "fail",
                {"findings": [finding.format() for finding in findings]},
            )
        )
    except Exception as exc:
        checks.append(check_item("frontend_dist_valid", "Vue 工作台构建产物引用完整", "fail", {"error": str(exc)}))

    try:
        from scripts.validate_training_alignment import validate_training_alignment

        errors = validate_training_alignment()
        checks.append(
            check_item(
                "training_alignment_valid",
                "培训要求对齐矩阵可校验",
                "pass" if not errors else "fail",
                {"errors": errors},
            )
        )
    except Exception as exc:
        checks.append(check_item("training_alignment_readable", "培训要求对齐矩阵可读取", "fail", {"error": str(exc)}))

    try:
        from scripts.validate_product_acceptance_matrix import validate_product_acceptance_matrix

        errors = validate_product_acceptance_matrix()
        checks.append(
            check_item(
                "product_acceptance_matrix_valid",
                "产品验收矩阵可校验",
                "pass" if not errors else "fail",
                {"errors": errors},
            )
        )
    except Exception as exc:
        checks.append(check_item("product_acceptance_matrix_readable", "产品验收矩阵可读取", "fail", {"error": str(exc)}))

    try:
        from scripts.validate_platform_setup import validate_platform_setup

        errors = validate_platform_setup(app_config)
        checks.append(
            check_item(
                "platform_setup_package_valid",
                "平台配置包可校验",
                "pass" if not errors else "fail",
                {"errors": errors},
            )
        )
    except Exception as exc:
        checks.append(check_item("platform_setup_package_readable", "平台配置包可读取", "fail", {"error": str(exc)}))

    try:
        from scripts.validate_platform_contract import validate_platform_contract

        errors = validate_platform_contract()
        checks.append(
            check_item(
                "platform_contract_valid",
                "平台插件契约与真实 API 可校验",
                "pass" if not errors else "fail",
                {"errors": errors},
            )
        )
    except Exception as exc:
        checks.append(check_item("platform_contract_readable", "平台插件契约可读取", "fail", {"error": str(exc)}))

    try:
        from scripts.validate_identity_gateway_contract import validate_identity_gateway_contract

        errors = validate_identity_gateway_contract()
        checks.append(
            check_item(
                "identity_gateway_contract_valid",
                "平台身份网关契约可校验",
                "pass" if not errors else "fail",
                {"errors": errors},
            )
        )
    except Exception as exc:
        checks.append(check_item("identity_gateway_contract_readable", "平台身份网关契约可读取", "fail", {"error": str(exc)}))

    try:
        from scripts.validate_knowledge_base_manifest import validate_knowledge_base_manifest

        errors = validate_knowledge_base_manifest()
        checks.append(
            check_item(
                "knowledge_base_manifest_valid",
                "平台知识库 manifest 可校验",
                "pass" if not errors else "fail",
                {"errors": errors},
            )
        )
    except Exception as exc:
        checks.append(check_item("knowledge_base_manifest_readable", "平台知识库 manifest 可读取", "fail", {"error": str(exc)}))

    checks.append(check_policy_sources())

    try:
        from tempfile import TemporaryDirectory

        from scripts.prepare_platform_operator_pack import prepare_operator_pack
        from scripts.validate_platform_operator_pack import validate_operator_pack

        with TemporaryDirectory(prefix="zhifutong_operator_pack_") as tmpdir:
            output_dir = Path(tmpdir) / "operator_pack"
            result = prepare_operator_pack(output_dir)
            findings = validate_operator_pack(output_dir)
        checks.append(
            check_item(
                "platform_operator_pack_valid",
                "平台操作包可生成并校验",
                "pass" if not findings and result.get("overall_status") != "blocked" else "fail",
                {
                    "overall_status": result.get("overall_status"),
                    "copied_file_count": result.get("copied_file_count"),
                    "findings": [finding.__dict__ for finding in findings],
                },
            )
        )
    except Exception as exc:
        checks.append(check_item("platform_operator_pack_valid", "平台操作包可生成并校验", "fail", {"error": str(exc)}))

    try:
        manifest = load_json(manifest_path)
        plugin_ids = {plugin["id"] for plugin in manifest.get("plugins", [])}
        checks.append(
            check_item(
                "plugin_manifest_required_plugins",
                "插件 manifest 声明三个平台插件",
                "pass" if REQUIRED_PLUGIN_IDS <= plugin_ids else "fail",
                {"plugin_ids": sorted(plugin_ids)},
            )
        )
        checks.append(
            check_item(
                "plugin_manifest_secret_auth",
                "插件 manifest 要求平台 Secret 保存 token",
                "pass" if manifest.get("auth", {}).get("required_for_public_deploy") is True else "fail",
                {"auth_type": manifest.get("auth", {}).get("type")},
            )
        )
    except Exception as exc:
        checks.append(check_item("plugin_manifest_readable", "插件 manifest 可读取", "fail", {"error": str(exc)}))

    try:
        openapi = load_json(openapi_path)
        paths = set(openapi.get("paths", {}))
        expected_paths = {"/excel/analyze", "/notice/generate", "/consult/ask"}
        bearer = openapi.get("components", {}).get("securitySchemes", {}).get("ZhifutongBearer", {})
        checks.append(
            check_item(
                "openapi_required_paths",
                "OpenAPI 可导入三个插件路径",
                "pass" if expected_paths <= paths else "fail",
                {"paths": sorted(paths & expected_paths)},
            )
        )
        checks.append(
            check_item(
                "openapi_bearer_security",
                "OpenAPI 声明 Bearer 鉴权",
                "pass" if bearer.get("type") == "http" and bearer.get("scheme") == "bearer" else "fail",
                {"security_scheme": bearer.get("type")},
            )
        )
    except Exception as exc:
        checks.append(check_item("openapi_readable", "OpenAPI 可读取", "fail", {"error": str(exc)}))

    try:
        from scripts.validate_dify_workflow_blueprint import validate_blueprint

        workflow = load_json(workflow_path)
        app_ids = {app["id"] for app in workflow.get("apps", [])}
        guard_ids = {guard["id"] for guard in workflow.get("guards", [])}
        workflow_errors = validate_blueprint(workflow)
        checks.append(
            check_item(
                "workflow_required_apps",
                "工作流蓝图覆盖三个业务智能体",
                "pass" if REQUIRED_WORKFLOW_APPS <= app_ids else "fail",
                {"app_ids": sorted(app_ids)},
            )
        )
        checks.append(
            check_item(
                "workflow_security_guards",
                "工作流蓝图包含 LLM 和咨询安全守卫",
                "pass"
                if {"guard_no_raw_student_data_to_llm", "guard_consult_requires_sources"} <= guard_ids
                else "fail",
                {"guard_ids": sorted(guard_ids)},
            )
        )
        checks.append(
            check_item(
                "workflow_blueprint_valid",
                "Dify 工作流蓝图安全门禁可校验",
                "pass" if not workflow_errors else "fail",
                {"errors": workflow_errors},
            )
        )
    except Exception as exc:
        checks.append(check_item("workflow_readable", "工作流蓝图可读取", "fail", {"error": str(exc)}))

    try:
        from scripts.validate_platform_evidence import validate_platform_evidence

        _, evidence_files, errors = validate_platform_evidence(evidence_template, allow_pending=True)
        checks.append(
            check_item(
                "evidence_template_valid",
                "平台证据模板结构可校验",
                "pass" if not errors else "fail",
                {"evidence_file_count": len(evidence_files), "errors": errors},
            )
        )
    except Exception as exc:
        checks.append(check_item("evidence_template_readable", "平台证据模板可读取", "fail", {"error": str(exc)}))

    return section("platform_assets", "平台资产", checks)


def call_check(label: str, callback: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    try:
        return callback()
    except Exception as exc:
        return check_item(label, label, "fail", {"error": str(exc)})


def check_api_smoke() -> dict[str, Any]:
    from fastapi.testclient import TestClient

    from zhifutong import consult
    from zhifutong.app import app
    from zhifutong.config import settings

    client = TestClient(app)
    auth_headers = {"Authorization": f"Bearer {settings.api_token}"} if settings.api_token else {}
    checks: list[dict[str, Any]] = []

    def health_check() -> dict[str, Any]:
        response = client.get("/healthz")
        payload = response.json()
        return check_item(
            "healthz",
            "/healthz 存活探针",
            "pass" if response.status_code == 200 and payload.get("status") == "ok" else "fail",
            {"status_code": response.status_code, "version": payload.get("version")},
        )

    checks.append(call_check("healthz", health_check))

    def ready_check() -> dict[str, Any]:
        response = client.get("/readyz")
        payload = response.json()
        readiness_checks = payload.get("checks", [])
        failed = [
            item.get("id")
            for item in readiness_checks
            if isinstance(item, dict) and item.get("status") != "pass"
        ]
        return check_item(
            "readyz",
            "/readyz 就绪探针",
            "pass" if response.status_code == 200 and payload.get("status") == "ready" and not failed else "fail",
            {"status_code": response.status_code, "failed": failed, "check_count": len(readiness_checks)},
        )

    checks.append(call_check("readyz", ready_check))

    def status_check() -> dict[str, Any]:
        response = client.get("/api/status")
        payload = response.json()
        return check_item(
            "api_status",
            "/api/status 服务状态",
            "pass" if response.status_code == 200 and payload.get("status") == "ok" else "fail",
            {
                "status_code": response.status_code,
                "api_auth_enabled": payload.get("api_auth_enabled"),
                "raw_detail_export_enabled": payload.get("raw_detail_export_enabled"),
            },
        )

    checks.append(call_check("api_status", status_check))

    def demo_check() -> dict[str, Any]:
        response = client.get("/demo/status")
        payload = response.json()
        return check_item(
            "demo_status",
            "/demo/status 演示能力",
            "pass"
            if response.status_code == 200 and payload.get("status") == "ready" and payload.get("sample_data_url")
            else "fail",
            {"status_code": response.status_code, "step_count": len(payload.get("steps", []))},
        )

    checks.append(call_check("demo_status", demo_check))

    def sample_check() -> dict[str, Any]:
        response = client.get("/sample-data/employment.xlsx")
        return check_item(
            "sample_data",
            "脱敏就业样例可下载",
            "pass" if response.status_code == 200 and response.content.startswith(b"PK") else "fail",
            {"status_code": response.status_code, "bytes": len(response.content)},
        )

    checks.append(call_check("sample_data", sample_check))

    def employment_check() -> dict[str, Any]:
        sample_path = PROJECT_ROOT / "sample_data" / "employment_sample_anonymized.xlsx"
        with sample_path.open("rb") as file_obj:
            response = client.post(
                "/excel/analyze",
                headers=auth_headers,
                files={
                    "excel_file": (
                        sample_path.name,
                        file_obj,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
                },
            )
        payload = response.json()
        ok = (
            response.status_code == 200
            and payload.get("status") == "success"
            and payload.get("total_count", 0) > 0
            and payload.get("data_quality_score") is not None
            and payload.get("brief_text")
        )
        return check_item(
            "employment_plugin_smoke",
            "就业数据分析插件脱敏样例冒烟",
            "pass" if ok else "fail",
            {
                "status_code": response.status_code,
                "total_count": payload.get("total_count"),
                "data_quality_score": payload.get("data_quality_score"),
                "has_brief": bool(payload.get("brief_text")),
            },
        )

    checks.append(call_check("employment_plugin_smoke", employment_check))

    def notice_check() -> dict[str, Any]:
        response = client.post(
            "/notice/generate",
            headers=auth_headers,
            json={
                "topic": "就业数据核查",
                "audience": "各学部、学院",
                "deadline": "2026年6月20日17:00前",
                "notice_type": "核查通知",
            },
        )
        payload = response.json()
        ok = response.status_code == 200 and payload.get("status") == "success" and payload.get("notice_text")
        return check_item(
            "notice_plugin_smoke",
            "通知生成插件冒烟",
            "pass" if ok else "fail",
            {
                "status_code": response.status_code,
                "notice_type": payload.get("notice_type"),
                "has_llm_prompt": bool(payload.get("llm_prompt")),
            },
        )

    checks.append(call_check("notice_plugin_smoke", notice_check))

    original_loader = consult.load_consult_knowledge
    original_provider = consult.get_default_embedding_provider
    consult.load_consult_knowledge = lambda: [
        {
            "source": "synthetic_consult_policy.md",
            "section": "网上签约后纸质三方",
            "content": "网签完成后，如学校或单位要求纸质三方，学生可在就业网下载协议并按学院、学校盖章流程办理。推荐表补办需按学院审核流程提交材料。",
        }
    ]
    consult.get_default_embedding_provider = lambda: None
    try:
        def consult_hit_check() -> dict[str, Any]:
            response = client.post(
                "/consult/ask",
                headers=auth_headers,
                json={"question": "网签后还需要纸质三方吗？"},
            )
            payload = response.json()
            ok = (
                response.status_code == 200
                and payload.get("retrieval_status") == "hit"
                and payload.get("handoff_required") is False
                and len(payload.get("citations", [])) > 0
            )
            return check_item(
                "consult_plugin_hit_smoke",
                "咨询问答插件命中知识库冒烟",
                "pass" if ok else "fail",
                {
                    "status_code": response.status_code,
                    "retrieval_status": payload.get("retrieval_status"),
                    "citation_count": len(payload.get("citations", [])),
                },
            )

        checks.append(call_check("consult_plugin_hit_smoke", consult_hit_check))

        def consult_miss_check() -> dict[str, Any]:
            response = client.post(
                "/consult/ask",
                headers=auth_headers,
                json={"question": "火星校区通行证如何办理？"},
            )
            payload = response.json()
            ok = (
                response.status_code == 200
                and payload.get("retrieval_status") == "not_found"
                and payload.get("handoff_required") is True
                and payload.get("citations") == []
            )
            return check_item(
                "consult_plugin_miss_smoke",
                "咨询问答插件未命中转人工冒烟",
                "pass" if ok else "fail",
                {"status_code": response.status_code, "retrieval_status": payload.get("retrieval_status")},
            )

        checks.append(call_check("consult_plugin_miss_smoke", consult_miss_check))

        def consult_sensitive_check() -> dict[str, Any]:
            sensitive_question = "手机号 " + "13800138000" + " 想咨询推荐表"
            response = client.post(
                "/consult/ask",
                headers=auth_headers,
                json={"question": sensitive_question},
            )
            payload = response.json()
            redaction = payload.get("redaction", {})
            ok = response.status_code == 200 and redaction.get("contains_sensitive_data") is True
            return check_item(
                "consult_plugin_redaction_smoke",
                "咨询问答插件敏感信息脱敏冒烟",
                "pass" if ok else "fail",
                {
                    "status_code": response.status_code,
                    "contains_sensitive_data": redaction.get("contains_sensitive_data"),
                    "redacted_fields": redaction.get("redacted_fields", []),
                },
            )

        checks.append(call_check("consult_plugin_redaction_smoke", consult_sensitive_check))
    finally:
        consult.load_consult_knowledge = original_loader
        consult.get_default_embedding_provider = original_provider

    return section("api_smoke", "API 插件冒烟", checks)


def check_release_safety(require_clean: bool) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    preflight_cmd = [sys.executable, str(PROJECT_ROOT / "scripts" / "preflight_release.py")]
    if require_clean:
        preflight_cmd.append("--require-clean")
    preflight = subprocess.run(
        preflight_cmd,
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    checks.append(
        check_item(
            "release_preflight",
            "发布预检通过",
            "pass" if preflight.returncode == 0 else "fail",
            {"output": (preflight.stdout + preflight.stderr).strip()},
        )
    )

    status_lines = [line for line in run_git(["status", "--porcelain"]).splitlines() if line]
    checks.append(
        check_item(
            "git_worktree_clean",
            "工作区干净",
            "pass" if not status_lines else ("fail" if require_clean else "warn"),
            {"dirty_count": len(status_lines)},
        )
    )

    try:
        from scripts.validate_env_template import DEFAULT_TEMPLATE, validate_template

        findings = validate_template(DEFAULT_TEMPLATE)
        checks.append(
            check_item(
                "env_template_valid",
                "环境模板安全校验通过",
                "pass" if not findings else "fail",
                {"finding_count": len(findings), "findings": [finding.format() for finding in findings]},
            )
        )
    except Exception as exc:
        checks.append(check_item("env_template_valid", "环境模板安全校验通过", "fail", {"error": str(exc)}))

    try:
        from scripts.audit_deployment_config import build_audit_report

        audit_report = build_audit_report(profile="local")
        checks.append(
            check_item(
                "deployment_config_audit",
                "部署配置审计可执行",
                "pass" if audit_report.get("overall_status") != "failed" else "fail",
                {
                    "profile": audit_report.get("profile"),
                    "overall_status": audit_report.get("overall_status"),
                },
            )
        )
    except Exception as exc:
        checks.append(check_item("deployment_config_audit", "部署配置审计可执行", "fail", {"error": str(exc)}))

    return section("release_safety", "发布安全", checks)


def check_platform_evidence(evidence: Path | None, require_evidence: bool) -> dict[str, Any]:
    from scripts.validate_platform_evidence import validate_platform_evidence

    if evidence is None:
        return section(
            "platform_evidence",
            "平台验收证据",
            [
                check_item(
                    "platform_evidence_pending",
                    "真实平台截图和端到端证据待补齐",
                    "fail" if require_evidence else "manual_required",
                    {
                        "template": "docs/platform/evidence_template.json",
                        "suggested_path": "platform_evidence/evidence.json",
                    },
                )
            ],
        )

    try:
        _, evidence_files, errors = validate_platform_evidence(evidence, allow_pending=False)
    except Exception as exc:
        errors = [str(exc)]
        evidence_files = []

    return section(
        "platform_evidence",
        "平台验收证据",
        [
            check_item(
                "platform_evidence_valid",
                "真实平台证据包校验通过",
                "pass" if not errors else "fail",
                {"evidence_file_count": len(evidence_files), "errors": errors},
            )
        ],
    )


def check_remote_smoke(remote_smoke: Path | None, require_remote_smoke: bool) -> dict[str, Any]:
    from scripts.build_release_package import (
        REQUIRED_REMOTE_SMOKE_CHECK_IDS,
        remote_smoke_audit_events_errors,
        remote_smoke_audit_summary_errors,
        remote_smoke_api_status_errors,
        remote_smoke_consult_sensitive_redaction_errors,
        remote_smoke_download_access_errors,
        remote_smoke_download_consistency_errors,
        remote_smoke_download_endpoint_errors,
        remote_smoke_notice_sensitive_redaction_errors,
        remote_smoke_operational_surface_errors,
        remote_smoke_protected_endpoint_errors,
        validate_remote_smoke_base_url,
        validate_remote_smoke_generated_at,
    )
    from scripts.verify_final_artifacts import scan_text

    if remote_smoke is None:
        return section(
            "remote_platform_smoke",
            "远程平台冒烟",
            [
                check_item(
                    "remote_smoke_pending",
                    "真实部署地址远程冒烟待补齐",
                    "fail" if require_remote_smoke else "manual_required",
                    {
                        "suggested_report": "/tmp/zhifutong_remote_smoke.json",
                        "command": "./scripts/remote_platform_smoke.py --base-url <https-backend-url> --token-env ZHIFUTONG_API_TOKEN --identity-secret-env ZHIFUTONG_IDENTITY_CONTEXT_SECRET --output /tmp/zhifutong_remote_smoke.json",
                    },
                )
            ],
        )

    errors: list[str] = []
    warnings: list[str] = []
    try:
        report = load_json(remote_smoke)
    except Exception as exc:
        report = {}
        errors.append(str(exc))

    checks = report.get("checks", [])
    check_by_id = {str(item.get("id")): item for item in checks if isinstance(item, dict)}
    check_statuses = [item.get("status") for item in checks if isinstance(item, dict)]
    failed_ids = [item.get("id") for item in checks if isinstance(item, dict) and item.get("status") == "fail"]
    warning_ids = [item.get("id") for item in checks if isinstance(item, dict) and item.get("status") == "warn"]
    missing_required_ids = sorted(REQUIRED_REMOTE_SMOKE_CHECK_IDS - set(check_by_id))
    non_pass_required_ids = sorted(
        check_id
        for check_id in REQUIRED_REMOTE_SMOKE_CHECK_IDS
        if check_id in check_by_id and check_by_id[check_id].get("status") != "pass"
    )
    base_url = str(report.get("base_url", ""))

    if report and report.get("schema_version") != "zhifutong.remote_platform_smoke.v1":
        errors.append("schema_version must be zhifutong.remote_platform_smoke.v1")
    if report:
        try:
            validate_remote_smoke_generated_at(report.get("generated_at"))
        except RuntimeError as exc:
            errors.append(str(exc))
    if report and report.get("overall_status") not in {"ready", "ready_with_warnings"}:
        errors.append(f"overall_status must be ready or ready_with_warnings, got {report.get('overall_status')}")
    if report and report.get("overall_status") == "ready_with_warnings":
        warnings.append("overall_status=ready_with_warnings")
    if report and not checks:
        errors.append("remote smoke report must contain checks")
    if missing_required_ids:
        errors.append("missing required checks: " + ", ".join(missing_required_ids))
    if failed_ids:
        errors.append("failed checks: " + ", ".join(str(item) for item in failed_ids))
    if non_pass_required_ids:
        errors.append("required checks must pass: " + ", ".join(non_pass_required_ids))
    if "api_status" in check_by_id:
        errors.extend(remote_smoke_api_status_errors(check_by_id["api_status"]))
    if "protected_endpoints_require_token" in check_by_id:
        errors.extend(remote_smoke_protected_endpoint_errors(check_by_id["protected_endpoints_require_token"]))
    if "operational_surfaces_require_token" in check_by_id:
        errors.extend(remote_smoke_operational_surface_errors(check_by_id["operational_surfaces_require_token"]))
    if "download_endpoint_requires_token" in check_by_id:
        errors.extend(remote_smoke_download_endpoint_errors(check_by_id["download_endpoint_requires_token"]))
    if "download_endpoint_allows_token" in check_by_id:
        errors.extend(remote_smoke_download_access_errors(check_by_id["download_endpoint_allows_token"]))
    if "download_endpoint_requires_token" in check_by_id and "download_endpoint_allows_token" in check_by_id:
        errors.extend(
            remote_smoke_download_consistency_errors(
                check_by_id["download_endpoint_requires_token"],
                check_by_id["download_endpoint_allows_token"],
            )
        )
    if "audit_events_requires_auditor" in check_by_id:
        errors.extend(remote_smoke_audit_events_errors(check_by_id["audit_events_requires_auditor"]))
    if "audit_summary_requires_auditor" in check_by_id:
        errors.extend(remote_smoke_audit_summary_errors(check_by_id["audit_summary_requires_auditor"]))
    if "consult_sensitive_redaction" in check_by_id:
        errors.extend(remote_smoke_consult_sensitive_redaction_errors(check_by_id["consult_sensitive_redaction"]))
    if "notice_sensitive_redaction" in check_by_id:
        errors.extend(remote_smoke_notice_sensitive_redaction_errors(check_by_id["notice_sensitive_redaction"]))
    if warning_ids:
        warnings.append("warning checks: " + ", ".join(str(item) for item in warning_ids))
    if report:
        try:
            validate_remote_smoke_base_url(
                base_url,
                require_https=report.get("overall_status") == "ready",
            )
        except RuntimeError as exc:
            errors.append(str(exc))
    if report:
        sensitive_findings = scan_text(str(remote_smoke), json.dumps(report, ensure_ascii=False))
        if sensitive_findings:
            errors.append("remote smoke report contains sensitive-looking values")
    else:
        sensitive_findings = []

    status = "fail" if errors else "warn" if warnings else "pass"
    return section(
        "remote_platform_smoke",
        "远程平台冒烟",
        [
            check_item(
                "remote_smoke_valid",
                "真实部署地址远程冒烟报告可用",
                status,
                {
                    "report": str(remote_smoke),
                    "base_url": base_url,
                    "overall_status": report.get("overall_status"),
                    "check_count": len(check_statuses),
                    "required_check_ids": sorted(REQUIRED_REMOTE_SMOKE_CHECK_IDS),
                    "missing_required_ids": missing_required_ids,
                    "non_pass_required_ids": non_pass_required_ids,
                    "failed_ids": failed_ids,
                    "warning_ids": warning_ids,
                    "sensitive_finding_count": len(sensitive_findings),
                    "sensitive_findings": [
                        {"source": finding.source, "message": finding.message}
                        for finding in sensitive_findings
                    ],
                    "errors": errors,
                    "warnings": warnings,
                },
            )
        ],
    )


def check_remote_smoke_consistency(evidence: Path | None, remote_smoke: Path | None) -> dict[str, Any] | None:
    if evidence is None or remote_smoke is None:
        return None

    from scripts.build_release_package import (
        ARCHIVED_REMOTE_SMOKE,
        archived_remote_smoke_file,
        collect_platform_evidence_files,
        file_sha256,
    )

    errors: list[str] = []
    details: dict[str, Any] = {
        "evidence": str(evidence),
        "remote_smoke": str(remote_smoke),
        "archived_remote_smoke": ARCHIVED_REMOTE_SMOKE,
    }
    try:
        evidence_files = collect_platform_evidence_files(evidence)
        archived = archived_remote_smoke_file(evidence_files)
        if not archived:
            errors.append(f"platform evidence must reference {ARCHIVED_REMOTE_SMOKE}")
        else:
            archived_sha = file_sha256(archived[0])
            remote_sha = file_sha256(remote_smoke)
            details.update(
                {
                    "archived_remote_smoke_path": str(archived[0]),
                    "archived_remote_smoke_sha256": archived_sha,
                    "remote_smoke_sha256": remote_sha,
                    "sha256_match": archived_sha == remote_sha,
                }
            )
            if archived_sha != remote_sha:
                errors.append(f"--remote-smoke must match platform evidence {ARCHIVED_REMOTE_SMOKE}")
    except Exception as exc:
        errors.append(str(exc))

    details["errors"] = errors
    return section(
        "remote_smoke_consistency",
        "远程冒烟证据一致性",
        [
            check_item(
                "remote_smoke_attachment_match",
                "证据包归档远程冒烟报告与命令参数一致",
                "pass" if not errors else "fail",
                details,
            )
        ],
    )


def overall_status(sections: list[dict[str, Any]]) -> str:
    statuses = {item["status"] for item in sections}
    if "fail" in statuses:
        return "failed"
    if "manual_required" in statuses:
        return "repo_ready_platform_pending"
    if "warn" in statuses:
        return "ready_with_warnings"
    return "ready"


def check_ids_by_status(sections: list[dict[str, Any]], statuses: set[str]) -> list[str]:
    ids: list[str] = []
    for item in sections:
        for check in item.get("checks", []):
            if check.get("status") in statuses:
                ids.append(f"{item.get('id')}:{check.get('id')}")
    return ids


def has_section_status(sections: list[dict[str, Any]], section_id: str, statuses: set[str]) -> bool:
    return any(item.get("id") == section_id and item.get("status") in statuses for item in sections)


def action_item(
    action_id: str,
    title: str,
    status: str,
    owner: str,
    summary: str,
    *,
    commands: list[str] | None = None,
    evidence_outputs: list[str] | None = None,
    blocked_by: list[str] | None = None,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "id": action_id,
        "title": title,
        "status": status,
        "owner": owner,
        "summary": summary,
        "commands": commands or [],
        "evidence_outputs": evidence_outputs or [],
        "blocked_by": blocked_by or [],
        "details": details or {},
    }


def build_next_actions(
    sections: list[dict[str, Any]],
    status: str,
    *,
    evidence: Path | None = None,
    remote_smoke: Path | None = None,
) -> list[dict[str, Any]]:
    evidence_arg = str(evidence or Path("../platform_evidence/evidence.json"))
    remote_smoke_arg = str(remote_smoke or Path("../platform_evidence/reports/remote_smoke.json"))
    failed_checks = check_ids_by_status(sections, {"fail"})
    warning_checks = check_ids_by_status(sections, {"warn"})
    manual_checks = check_ids_by_status(sections, {"manual_required"})
    remote_pending = has_section_status(sections, "remote_platform_smoke", {"manual_required"})
    evidence_pending = has_section_status(sections, "platform_evidence", {"manual_required"})
    remote_ready = has_section_status(sections, "remote_platform_smoke", {"pass"})
    evidence_ready = has_section_status(sections, "platform_evidence", {"pass"})
    consistency_ready = has_section_status(sections, "remote_smoke_consistency", {"pass"})

    if status == "failed":
        actions = [
            action_item(
                "repair_failed_checks",
                "修复阻断检查",
                "required",
                "项目维护者",
                "先修复 failed 检查项，再重新运行平台产品自检。",
                commands=[
                    "./scripts/platform_readiness.py --output /tmp/zhifutong_platform_readiness.json",
                ],
                details={"failed_checks": failed_checks, "warning_checks": warning_checks},
            )
        ]
        if manual_checks:
            actions.append(
                action_item(
                    "complete_manual_evidence",
                    "补齐人工证据",
                    "blocked",
                    "平台配置人员",
                    "阻断项修复后，再补齐真实平台证据和远程冒烟。",
                    blocked_by=failed_checks,
                    details={"manual_checks": manual_checks},
                )
            )
        return actions

    if status == "ready_with_warnings":
        return [
            action_item(
                "resolve_readiness_warnings",
                "处理非阻断告警",
                "recommended",
                "项目维护者",
                "处理 warn 检查项后再进入最终交付，避免把排查态报告作为正式证据。",
                commands=[
                    f"./scripts/platform_readiness.py --evidence {evidence_arg} --remote-smoke {remote_smoke_arg} --require-evidence --require-remote-smoke --require-clean --output /tmp/zhifutong_platform_readiness_final.json",
                ],
                details={"warning_checks": warning_checks},
            )
        ]

    if status == "ready":
        return [
            action_item(
                "run_final_product_gate",
                "运行最终产品闸门",
                "ready",
                "项目维护者",
                "readiness 已 ready，可以生成最终 release 包并归档闸门报告。",
                commands=[
                    f"./scripts/final_product_gate.py --evidence {evidence_arg} --remote-smoke {remote_smoke_arg}",
                ],
                evidence_outputs=[
                    "/tmp/zhifutong_final_product_gate.json",
                    "最终 release zip",
                ],
            )
        ]

    actions: list[dict[str, Any]] = []
    if remote_pending:
        actions.append(
            action_item(
                "deploy_backend_https",
                "部署平台可访问 HTTPS 后端",
                "manual_required",
                "部署负责人",
                "将 FastAPI 服务部署到真实 HTTPS 地址，并在部署平台配置 API token、签名身份密钥、CORS 和短期输出留存。",
                commands=[
                    "./scripts/audit_deployment_config.py --profile platform --env-file .env --output /tmp/zhifutong_deployment_config_audit_platform.json",
                ],
                evidence_outputs=[
                    "ZHIFUTONG_BACKEND_BASE_URL=<https-backend-url>",
                    "/tmp/zhifutong_deployment_config_audit_platform.json",
                ],
            )
        )
        actions.append(
            action_item(
                "run_remote_smoke",
                "运行真实远程冒烟",
                "manual_required",
                "部署负责人",
                "用平台实际调用的 base_url 运行远程冒烟，报告必须是 overall_status=ready。",
                commands=[
                    "./scripts/remote_platform_smoke.py --base-url \"$ZHIFUTONG_BACKEND_BASE_URL\" --token-env ZHIFUTONG_API_TOKEN --identity-secret-env ZHIFUTONG_IDENTITY_CONTEXT_SECRET --output /tmp/zhifutong_remote_smoke.json",
                ],
                evidence_outputs=["/tmp/zhifutong_remote_smoke.json"],
                blocked_by=["deploy_backend_https"],
            )
        )

    if evidence_pending:
        actions.append(
            action_item(
                "complete_platform_evidence",
                "补齐平台配置和截图证据",
                "manual_required",
                "平台配置人员",
                "在 https://chat.dlut.edu.cn/ 完成智能体、知识库、插件、工作流、推荐问题和团队权限配置，用脱敏样例跑端到端并补齐 evidence.json。",
                commands=[
                    "./scripts/init_platform_evidence.py --backend-base-url \"$ZHIFUTONG_BACKEND_BASE_URL\"",
                    "./scripts/platform_evidence_report.py --evidence ../platform_evidence/evidence.json --output /tmp/zhifutong_platform_evidence_gap_report.md",
                ],
                evidence_outputs=[
                    "../platform_evidence/evidence.json",
                    "../platform_evidence/screenshots/",
                    "/tmp/zhifutong_platform_evidence_gap_report.md",
                ],
                blocked_by=["deploy_backend_https"] if remote_pending else [],
            )
        )

    archive_blockers: list[str] = []
    if remote_pending:
        archive_blockers.append("run_remote_smoke")
    if evidence_pending:
        archive_blockers.append("complete_platform_evidence")
    if remote_pending or evidence_pending or not consistency_ready:
        actions.append(
            action_item(
                "archive_remote_smoke",
                "归档远程冒烟到证据包",
                "blocked" if archive_blockers else "manual_required",
                "平台配置人员",
                "用 record_remote_smoke_evidence.py 把同一份 ready 远程冒烟报告归档进 platform_evidence/reports/remote_smoke.json。",
                commands=[
                    "./scripts/record_remote_smoke_evidence.py --evidence ../platform_evidence/evidence.json --remote-smoke /tmp/zhifutong_remote_smoke.json --force",
                ],
                evidence_outputs=["../platform_evidence/reports/remote_smoke.json"],
                blocked_by=archive_blockers,
            )
        )

    final_blockers: list[str] = []
    if not remote_ready:
        final_blockers.append("run_remote_smoke")
    if not evidence_ready:
        final_blockers.append("complete_platform_evidence")
    if not consistency_ready:
        final_blockers.append("archive_remote_smoke")
    actions.append(
        action_item(
            "run_final_readiness_and_gate",
            "运行最终自检和产品闸门",
            "blocked" if final_blockers else "ready",
            "项目维护者",
            "证据、远程冒烟和归档一致性都通过后，运行最终 readiness 与 final_product_gate 生成可提交 release 包。",
            commands=[
                f"./scripts/platform_readiness.py --evidence {evidence_arg} --remote-smoke {remote_smoke_arg} --require-evidence --require-remote-smoke --require-clean --output /tmp/zhifutong_platform_readiness_final.json",
                f"./scripts/final_product_gate.py --evidence {evidence_arg} --remote-smoke {remote_smoke_arg}",
            ],
            evidence_outputs=[
                "/tmp/zhifutong_platform_readiness_final.json",
                "/tmp/zhifutong_final_product_gate.json",
                "最终 release zip",
            ],
            blocked_by=final_blockers,
        )
    )
    return actions


def build_readiness_report(
    evidence: Path | None = None,
    remote_smoke: Path | None = None,
    require_evidence: bool = False,
    require_remote_smoke: bool = False,
    require_clean: bool = False,
) -> dict[str, Any]:
    sections = [
        check_delivery_materials(),
        check_platform_assets(),
        check_api_smoke(),
        check_release_safety(require_clean=require_clean),
        check_remote_smoke(remote_smoke=remote_smoke, require_remote_smoke=require_remote_smoke),
        check_platform_evidence(evidence=evidence, require_evidence=require_evidence),
    ]
    consistency_section = check_remote_smoke_consistency(evidence=evidence, remote_smoke=remote_smoke)
    if consistency_section is not None:
        sections.append(consistency_section)
    status = overall_status(sections)
    next_actions = build_next_actions(
        sections,
        status,
        evidence=evidence,
        remote_smoke=remote_smoke,
    )
    return {
        "schema_version": "zhifutong.platform_readiness.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "overall_status": status,
        "git": {
            "branch": run_git(["branch", "--show-current"]),
            "commit": run_git(["rev-parse", "--short", "HEAD"]),
        },
        "sections": sections,
        "next_actions": next_actions,
        "next_action": (
            "在大工平台完成真实配置、远程冒烟和 platform_evidence/evidence.json 校验。"
            if status == "repo_ready_platform_pending"
            else "修复 failed 检查项后重新运行平台产品自检。"
            if status == "failed"
            else "可进入平台发布前人工复核。"
        ),
    }


def markdown_list(items: list[str], *, empty_text: str = "无") -> str:
    if not items:
        return f"- {empty_text}"
    return "\n".join(f"- `{item}`" for item in items)


def render_action_plan_markdown(report: dict[str, Any]) -> str:
    sections = [
        "# 智服通平台上线行动清单",
        "",
        f"- 生成时间：`{report.get('generated_at', '')}`",
        f"- readiness 状态：`{report.get('overall_status', '')}`",
        f"- Git 分支：`{report.get('git', {}).get('branch', '')}`",
        f"- Git 提交：`{report.get('git', {}).get('commit', '')}`",
        "",
        "本清单由 `platform_readiness.py` 根据当前检查结果生成。命令只引用环境变量名，不写入真实 token、身份密钥或平台截图。",
        "",
    ]
    for index, action in enumerate(report.get("next_actions", []), start=1):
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


def print_summary(report: dict[str, Any]) -> None:
    print(f"Platform readiness: {report['overall_status']}")
    for item in report["sections"]:
        print(f"- {item['id']}: {item['status']}")
        for check in item["checks"]:
            if check["status"] != "pass":
                print(f"  - {check['id']}: {check['status']}")
    print(f"Next action: {report['next_action']}")
    next_actions = report.get("next_actions", [])
    if next_actions:
        print("Action plan:")
        for action in next_actions[:5]:
            print(f"- {action['id']}: {action['status']} -> {action['summary']}")


def main() -> int:
    reexec_with_project_venv()

    parser = argparse.ArgumentParser(description="Generate Zhifutong platform product readiness report.")
    parser.add_argument("--output", type=Path, default=None, help="Optional JSON report output path.")
    parser.add_argument("--action-plan-output", type=Path, default=None, help="Optional Markdown action plan output path.")
    parser.add_argument("--evidence", type=Path, default=None, help="Optional final platform evidence.json path.")
    parser.add_argument("--remote-smoke", type=Path, default=None, help="Optional remote platform smoke JSON report.")
    parser.add_argument(
        "--require-evidence",
        action="store_true",
        help="Fail when final platform evidence is missing or incomplete.",
    )
    parser.add_argument(
        "--require-remote-smoke",
        action="store_true",
        help="Fail when the remote platform smoke report is missing or failed.",
    )
    parser.add_argument(
        "--require-clean",
        action="store_true",
        help="Fail when the Git working tree is not clean.",
    )
    args = parser.parse_args()

    report = build_readiness_report(
        evidence=args.evidence,
        remote_smoke=args.remote_smoke,
        require_evidence=args.require_evidence,
        require_remote_smoke=args.require_remote_smoke,
        require_clean=args.require_clean,
    )
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Platform readiness report written: {args.output}")
    if args.action_plan_output:
        args.action_plan_output.parent.mkdir(parents=True, exist_ok=True)
        args.action_plan_output.write_text(render_action_plan_markdown(report), encoding="utf-8")
        print(f"Platform readiness action plan written: {args.action_plan_output}")

    print_summary(report)
    return 1 if report["overall_status"] == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
