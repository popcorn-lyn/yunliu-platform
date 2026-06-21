import importlib.util
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from image_fixtures import png_screenshot


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "platform_evidence_report.py"
TEMPLATE_PATH = REPO_ROOT / "docs" / "platform" / "evidence_template.json"
REMOTE_BASE_URL = "https://zhifutong-demo.dlut.edu.cn"
FAKE_SCREENSHOT = png_screenshot()


def load_report_module():
    spec = importlib.util.spec_from_file_location("platform_evidence_report", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def git_short_sha() -> str:
    result = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=REPO_ROOT,
        check=True,
        text=True,
        stdout=subprocess.PIPE,
    )
    return result.stdout.strip()


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def remote_smoke_payload() -> dict:
    return {
        "schema_version": "zhifutong.remote_platform_smoke.v1",
        "generated_at": "2026-06-20T20:00:00+00:00",
        "base_url": REMOTE_BASE_URL,
        "overall_status": "ready",
        "checks": [
            {"id": "healthz", "label": "/healthz 存活探针", "status": "pass", "details": {}},
            {"id": "readyz", "label": "/readyz 就绪探针", "status": "pass", "details": {}},
            {"id": "frontend_app", "label": "/app/ Vue 工作台入口", "status": "pass", "details": {}},
            {"id": "frontend_assets", "label": "/app/ 引用资源可访问", "status": "pass", "details": {}},
            {
                "id": "api_status",
                "label": "/api/status 服务状态",
                "status": "pass",
                "details": {
                    "api_auth_enabled": True,
                    "signed_identity_context_enabled": True,
                    "historical_outputs_exposed": False,
                    "output_ttl_hours": 24,
                    "audit_retention_days": 30,
                    "raw_detail_export_enabled": False,
                },
        },
        {"id": "demo_status", "label": "/demo/status 演示能力", "status": "pass", "details": {}},
        {
            "id": "audit_events_requires_auditor",
            "label": "/audit/events 审计明细需审计身份",
            "status": "pass",
            "details": {
                "identity_secret_configured": True,
                "non_auditor_status_code": 403,
                "auditor_status_code": 200,
                "limit": 1,
                "returned_count": 1,
                "has_events_array": True,
                "sensitive_finding_count": 0,
                "sensitive_finding_types": [],
            },
        },
        {
            "id": "audit_summary_requires_auditor",
            "label": "/audit/summary 审计汇总需审计身份",
            "status": "pass",
                "details": {
                    "identity_secret_configured": True,
                    "non_auditor_status_code": 403,
                    "auditor_status_code": 200,
                    "window_days": 7,
                    "total_events": 3,
                    "aggregate_fields": [
                        "by_event",
                        "by_status_code",
                        "by_actor",
                        "by_role",
                        "top_paths",
                        "denied_events",
                    ],
                },
            },
            {"id": "employment_analyze", "label": "/excel/analyze 就业数据分析插件", "status": "pass", "details": {}},
            {"id": "notice_generate", "label": "/notice/generate 通知生成插件", "status": "pass", "details": {}},
            {
                "id": "notice_sensitive_redaction",
                "label": "/notice/generate 通知敏感输入脱敏",
                "status": "pass",
                "details": {
                    "status_code": 200,
                    "contains_sensitive_data": True,
                    "redacted_fields": ["phone", "student_id"],
                    "sensitive_finding_count": 0,
                    "sensitive_finding_types": [],
                },
            },
            {"id": "consult_ask", "label": "/consult/ask 咨询问答插件", "status": "pass", "details": {}},
            {
                "id": "consult_sensitive_redaction",
                "label": "/consult/ask 咨询敏感输入脱敏",
                "status": "pass",
                "details": {
                    "status_code": 200,
                    "contains_sensitive_data": True,
                    "redacted_fields": ["phone", "student_id"],
                    "sensitive_finding_count": 0,
                    "sensitive_finding_types": [],
                },
            },
            {
                "id": "protected_endpoints_require_token",
                "label": "受保护插件拒绝无 token 请求",
                "status": "pass",
                "details": {
                    "status_codes": {
                        "employment_analyze": 401,
                        "notice_generate": 401,
                        "consult_ask": 401,
                    }
                },
            },
            {
                "id": "operational_surfaces_require_token",
                "label": "运维和接口文档入口拒绝无 token 请求",
                "status": "pass",
                "details": {
                    "status_codes": {
                        "files": 401,
                        "docs": 401,
                        "redoc": 401,
                        "openapi_json": 401,
                    }
                },
            },
            {
                "id": "download_endpoint_requires_token",
                "label": "生成文件下载入口拒绝无 token 请求",
                "status": "pass",
                "details": {
                    "download_path": "/download/safe.xlsx",
                    "status_code": 401,
                },
            },
            {
                "id": "download_endpoint_allows_token",
                "label": "生成文件下载入口允许 token 请求",
                "status": "pass",
                "details": {
                    "download_path": "/download/safe.xlsx",
                    "status_code": 200,
                    "content_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    "byte_count": 8,
                    "xlsx_zip_header": True,
                },
            },
        ],
    }


def complete_evidence(tmp_path: Path) -> Path:
    evidence_dir = tmp_path / "platform_evidence"
    data = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
    data["agent"].update(
        {
            "platform_app_id": "app-demo",
            "backend_base_url": REMOTE_BASE_URL,
            "configured_by": "team",
            "configured_at": "2026-06-20T20:00:00+08:00",
            "repo_commit": git_short_sha(),
        }
    )
    data["security_confirmations"] = {
        key: True for key in data["security_confirmations"]
    }
    for section_name in ("configuration_evidence", "acceptance_cases"):
        for item in data[section_name]:
            item["status"] = "passed"
            item["notes"] = "已使用脱敏样例完成。"
            for relative_path in item["evidence_files"]:
                path = evidence_dir / relative_path
                path.parent.mkdir(parents=True, exist_ok=True)
                if relative_path.startswith("screenshots/"):
                    path.write_bytes(FAKE_SCREENSHOT)
                elif relative_path == "reports/remote_smoke.json":
                    path.write_text(
                        json.dumps(remote_smoke_payload(), ensure_ascii=False, indent=2),
                        encoding="utf-8",
                    )
                else:
                    path.write_text('{"status":"ready"}\n', encoding="utf-8")

    remote_report = evidence_dir / "reports" / "remote_smoke.json"
    remote_payload = json.loads(remote_report.read_text(encoding="utf-8"))
    remote_case = {
        item["id"]: item for item in data["acceptance_cases"]
    }["remote_plugin_chain_and_final_gate"]
    remote_case["notes"] = (
        "远程冒烟已归档；"
        f"overall_status={remote_payload['overall_status']}; "
        f"generated_at={remote_payload['generated_at']}; "
        f"check_count={len(remote_payload['checks'])}; "
        f"base_url={remote_payload['base_url']}; "
        f"sha256={file_sha256(remote_report)}"
    )

    evidence_path = evidence_dir / "evidence.json"
    evidence_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return evidence_path


def test_platform_evidence_report_uses_template_when_evidence_is_missing(tmp_path):
    report_module = load_report_module()
    missing_evidence = tmp_path / "platform_evidence" / "evidence.json"

    report = report_module.build_gap_report(missing_evidence)
    markdown = report_module.render_markdown(report)

    assert report["overall_status"] == "pending"
    assert report["source_type"] == "template"
    assert report["summaries"]["agent_metadata"]["passed"] == 1
    assert report["summaries"]["agent_metadata"]["pending"] == 5
    assert report["summaries"]["configuration_evidence"]["pending"] == 9
    assert report["summaries"]["acceptance_cases"]["pending"] == 11
    assert report["summaries"]["security_confirmations"]["pending"] == 6
    assert "智能体元数据待补" in markdown
    assert "backend_base_url" in markdown
    assert "screenshots/01_agent_home.png" in markdown
    assert "平台权限仅团队成员可见" in markdown
    assert "尚未发现实际证据包" in markdown


def test_platform_evidence_report_marks_complete_evidence_ready(tmp_path):
    report_module = load_report_module()
    evidence = complete_evidence(tmp_path)

    report = report_module.build_gap_report(evidence)
    markdown = report_module.render_markdown(report)

    assert report["overall_status"] == "ready"
    assert report["source_type"] == "evidence"
    assert report["summaries"]["agent_metadata"]["passed"] == 6
    assert report["summaries"]["configuration_evidence"]["passed"] == 9
    assert report["summaries"]["acceptance_cases"]["passed"] == 11
    assert report["summaries"]["security_confirmations"]["passed"] == 6
    assert "无待补项" in markdown
    assert "待补证据" not in markdown


def test_platform_evidence_report_cli_writes_markdown(tmp_path):
    output_path = tmp_path / "evidence_report.md"
    result = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--output", str(output_path)],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Platform evidence gap report written" in result.stdout
    assert output_path.is_file()
    content = output_path.read_text(encoding="utf-8")
    assert "# 智服通平台证据缺口报告" in content
    assert "总体状态：`pending`" in content


def test_platform_evidence_report_fail_on_incomplete(tmp_path):
    output_path = tmp_path / "evidence_report.md"
    missing_evidence = tmp_path / "platform_evidence" / "evidence.json"
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_PATH),
            "--evidence",
            str(missing_evidence),
            "--output",
            str(output_path),
            "--fail-on-incomplete",
        ],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 1
    assert output_path.is_file()
    assert "Overall status: pending" in result.stdout
