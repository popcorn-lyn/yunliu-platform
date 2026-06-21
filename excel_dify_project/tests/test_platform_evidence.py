import importlib.util
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from image_fixtures import png_screenshot


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "validate_platform_evidence.py"
TEMPLATE_PATH = REPO_ROOT / "docs" / "platform" / "evidence_template.json"
REMOTE_BASE_URL = "https://zhifutong-demo.dlut.edu.cn"
FAKE_SCREENSHOT = png_screenshot()
SMALL_SCREENSHOT = png_screenshot(width=320, height=180)
HEADER_ONLY_SCREENSHOT = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR"
    b"\x00\x00\x05\x00"
    b"\x00\x00\x02\xd0"
    b"\x08\x02\x00\x00\x00"
    b"\x00\x00\x00\x00"
    + b"\x00" * 2048
)


def screenshot_with_text_metadata(text: str) -> bytes:
    return png_screenshot(metadata_text=text)


def screenshot_with_compressed_metadata(text: str) -> bytes:
    return png_screenshot(compressed_metadata_text=text)


def corrupt_png_idat_payload(content: bytes) -> bytes:
    marker = b"IDAT"
    index = content.index(marker)
    data_start = index + len(marker)
    corrupted = bytearray(content)
    corrupted[data_start] ^= 0xFF
    return bytes(corrupted)


def load_evidence_module():
    spec = importlib.util.spec_from_file_location("validate_platform_evidence", SCRIPT_PATH)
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


def remote_smoke_payload(*, overall_status: str = "ready") -> dict:
    checks = [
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
    ]
    if overall_status == "ready_with_warnings":
        checks.insert(0, {"id": "public_https", "label": "公开平台回调地址应使用 HTTPS", "status": "warn", "details": {}})
    if overall_status == "failed":
        next(item for item in checks if item["id"] == "employment_analyze")["status"] = "fail"
    return {
        "schema_version": "zhifutong.remote_platform_smoke.v1",
        "generated_at": "2026-06-20T20:00:00+00:00",
        "base_url": REMOTE_BASE_URL,
        "overall_status": overall_status,
        "checks": checks,
    }


def complete_evidence(tmp_path: Path) -> Path:
    evidence_dir = tmp_path / "platform_evidence"
    screenshot_dir = evidence_dir / "screenshots"
    screenshot_dir.mkdir(parents=True)

    data = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
    data["agent"].update(
        {
            "platform_app_id": "app-zhifutong-20260620",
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


def test_platform_evidence_template_shape_allows_pending():
    result = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), str(TEMPLATE_PATH), "--allow-pending"],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Platform evidence validated" in result.stdout


def test_platform_evidence_template_is_not_final_evidence():
    result = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), str(TEMPLATE_PATH)],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 1
    assert "status must be passed" in result.stderr
    assert "security_confirmations.team_only_permissions must be true" in result.stderr


def test_complete_platform_evidence_passes_and_lists_files(tmp_path):
    evidence = complete_evidence(tmp_path)
    validator = load_evidence_module()

    data, evidence_files, errors = validator.validate_platform_evidence(evidence)

    assert errors == []
    assert data["agent"]["name"] == "智服通学生服务中心智能体"
    assert "screenshots/01_agent_home.png" in evidence_files
    assert "screenshots/14_sensitive_redaction.png" in evidence_files
    assert "reports/remote_smoke.json" in evidence_files


def test_platform_evidence_rejects_sensitive_notes(tmp_path):
    evidence = complete_evidence(tmp_path)
    data = json.loads(evidence.read_text(encoding="utf-8"))
    data["configuration_evidence"][0]["notes"] = (
        "临时 token Authorization: " + "Bearer " + "abcdefghijklmnopqrstuvwxyz"
    )
    evidence.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)

    assert any("bearer_token" in error for error in errors)


def test_platform_evidence_rejects_identity_secret_and_signature_notes(tmp_path):
    evidence = complete_evidence(tmp_path)
    data = json.loads(evidence.read_text(encoding="utf-8"))
    identity_secret = "real-identity-context-secret-1234567890"
    signature = "sha256=" + "a" * 64
    data["acceptance_cases"][0]["notes"] = (
        f"ZHIFUTONG_IDENTITY_CONTEXT_SECRET={identity_secret}; "
        f"X-Zhifutong-Identity-Signature: {signature}"
    )
    evidence.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)
    rendered = "\n".join(errors)

    assert "identity_context_secret_assignment" in rendered
    assert "identity_signature_header" in rendered
    assert identity_secret not in rendered
    assert signature not in rendered


def test_platform_evidence_rejects_stale_repo_commit(tmp_path):
    evidence = complete_evidence(tmp_path)
    data = json.loads(evidence.read_text(encoding="utf-8"))
    data["agent"]["repo_commit"] = "0000000"
    evidence.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)

    assert "agent.repo_commit must match the current Git HEAD" in errors


def test_platform_evidence_rejects_missing_or_placeholder_platform_app_id(tmp_path):
    evidence = complete_evidence(tmp_path)
    data = json.loads(evidence.read_text(encoding="utf-8"))
    data["agent"]["platform_app_id"] = "<app-id>"
    evidence.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)

    assert "agent.platform_app_id must be a real platform app id, not a placeholder" in errors


def test_platform_evidence_rejects_placeholder_configured_by(tmp_path):
    evidence = complete_evidence(tmp_path)
    data = json.loads(evidence.read_text(encoding="utf-8"))
    data["agent"]["configured_by"] = "TODO"
    evidence.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)

    assert "agent.configured_by must identify a real platform configurator, not a placeholder" in errors


def test_platform_evidence_rejects_duplicate_evidence_ids(tmp_path):
    evidence = complete_evidence(tmp_path)
    data = json.loads(evidence.read_text(encoding="utf-8"))
    data["configuration_evidence"].append(dict(data["configuration_evidence"][0]))
    data["acceptance_cases"].append(dict(data["acceptance_cases"][0]))
    evidence.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)

    assert "configuration_evidence contains duplicate id: agent_home" in errors
    assert "acceptance_cases contains duplicate id: product_scope_and_platform_entry" in errors


def test_platform_evidence_rejects_spoofed_platform_url(tmp_path):
    evidence = complete_evidence(tmp_path)
    data = json.loads(evidence.read_text(encoding="utf-8"))
    data["agent"]["platform_url"] = "https://chat.dlut.edu.cn.evil.example/app"
    evidence.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)

    assert "agent.platform_url must point to https://chat.dlut.edu.cn" in errors


def test_platform_evidence_rejects_missing_backend_base_url(tmp_path):
    evidence = complete_evidence(tmp_path)
    data = json.loads(evidence.read_text(encoding="utf-8"))
    data["agent"]["backend_base_url"] = ""
    evidence.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)

    assert "agent.backend_base_url is required for final evidence" in errors


def test_platform_evidence_rejects_backend_base_url_mismatch(tmp_path):
    evidence = complete_evidence(tmp_path)
    data = json.loads(evidence.read_text(encoding="utf-8"))
    data["agent"]["backend_base_url"] = "https://other-demo.dlut.edu.cn"
    evidence.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)

    assert "agent.backend_base_url must match reports/remote_smoke.json base_url" in errors


def test_platform_evidence_rejects_placeholder_backend_base_url(tmp_path):
    evidence = complete_evidence(tmp_path)
    data = json.loads(evidence.read_text(encoding="utf-8"))
    data["agent"]["backend_base_url"] = "https://demo.example.edu"
    evidence.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)

    assert "agent.backend_base_url must be a real backend URL, not a placeholder" in errors


def test_platform_evidence_rejects_localhost_backend_base_url(tmp_path):
    evidence = complete_evidence(tmp_path)
    data = json.loads(evidence.read_text(encoding="utf-8"))
    data["agent"]["backend_base_url"] = "https://localhost:8010"
    evidence.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)

    assert "agent.backend_base_url must not point to localhost or loopback addresses" in errors


def test_platform_evidence_rejects_non_ascii_backend_placeholder(tmp_path):
    evidence = complete_evidence(tmp_path)
    data = json.loads(evidence.read_text(encoding="utf-8"))
    data["agent"]["backend_base_url"] = "https://\u771f\u5b9e\u540e\u7aef\u57df\u540d"
    evidence.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)

    assert "agent.backend_base_url must be a real backend URL, not a placeholder" in errors


def test_platform_evidence_rejects_configured_at_without_timezone(tmp_path):
    evidence = complete_evidence(tmp_path)
    data = json.loads(evidence.read_text(encoding="utf-8"))
    data["agent"]["configured_at"] = "2026-06-20T20:00:00"
    evidence.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)

    assert "agent.configured_at must include a timezone offset" in errors


def test_platform_evidence_rejects_future_configured_at(tmp_path):
    evidence = complete_evidence(tmp_path)
    data = json.loads(evidence.read_text(encoding="utf-8"))
    data["agent"]["configured_at"] = "2999-01-01T00:00:00+08:00"
    evidence.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)

    assert "agent.configured_at must not be in the future" in errors


def test_platform_evidence_rejects_placeholder_screenshot(tmp_path):
    evidence = complete_evidence(tmp_path)
    screenshot = evidence.parent / "screenshots" / "01_agent_home.png"
    screenshot.write_bytes(b"redacted screenshot placeholder")

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)
    rendered = "\n".join(errors)

    assert "screenshots/01_agent_home.png" in rendered
    assert "too small" in rendered
    assert "placeholder" in rendered


def test_platform_evidence_rejects_low_resolution_screenshot(tmp_path):
    evidence = complete_evidence(tmp_path)
    screenshot = evidence.parent / "screenshots" / "01_agent_home.png"
    screenshot.write_bytes(SMALL_SCREENSHOT)

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)
    rendered = "\n".join(errors)

    assert "screenshots/01_agent_home.png" in rendered
    assert "resolution is too small" in rendered
    assert "320x180" in rendered


def test_platform_evidence_rejects_header_only_screenshot(tmp_path):
    evidence = complete_evidence(tmp_path)
    screenshot = evidence.parent / "screenshots" / "01_agent_home.png"
    screenshot.write_bytes(HEADER_ONLY_SCREENSHOT)

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)
    rendered = "\n".join(errors)

    assert "screenshots/01_agent_home.png" in rendered
    assert "has no image payload" in rendered


def test_platform_evidence_rejects_corrupt_png_payload(tmp_path):
    evidence = complete_evidence(tmp_path)
    screenshot = evidence.parent / "screenshots" / "01_agent_home.png"
    screenshot.write_bytes(corrupt_png_idat_payload(FAKE_SCREENSHOT))

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)
    rendered = "\n".join(errors)

    assert "screenshots/01_agent_home.png" in rendered
    assert "has no image payload" in rendered


def test_platform_evidence_rejects_sensitive_screenshot_metadata(tmp_path):
    evidence = complete_evidence(tmp_path)
    screenshot = evidence.parent / "screenshots" / "01_agent_home.png"
    sensitive_phone = "13800138000"
    screenshot.write_bytes(screenshot_with_text_metadata("review contact " + sensitive_phone))

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)
    rendered = "\n".join(errors)

    assert "screenshots/01_agent_home.png" in rendered
    assert "metadata contains sensitive-looking value: phone_number" in rendered
    assert sensitive_phone not in rendered


def test_platform_evidence_rejects_sensitive_compressed_screenshot_metadata(tmp_path):
    evidence = complete_evidence(tmp_path)
    screenshot = evidence.parent / "screenshots" / "01_agent_home.png"
    sensitive_phone = "13800138000"
    screenshot.write_bytes(
        screenshot_with_compressed_metadata("operator review contact " + sensitive_phone)
    )

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)
    rendered = "\n".join(errors)

    assert "screenshots/01_agent_home.png" in rendered
    assert "metadata contains sensitive-looking value: phone_number" in rendered
    assert sensitive_phone not in rendered


def test_platform_evidence_rejects_sensitive_referenced_text_file(tmp_path):
    evidence = complete_evidence(tmp_path)
    remote_report = evidence.parent / "reports" / "remote_smoke.json"
    sensitive_phone = "13800138000"
    remote_report.write_text(
        json.dumps({"notes": "截图里出现手机号 " + sensitive_phone}, ensure_ascii=False),
        encoding="utf-8",
    )

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)
    rendered = "\n".join(errors)

    assert "evidence file reports/remote_smoke.json contains sensitive-looking value: phone_number" in rendered
    assert sensitive_phone not in rendered


def test_platform_evidence_rejects_x_api_token_header_in_text_evidence(tmp_path):
    evidence = complete_evidence(tmp_path)
    token = "real-production-token-123456"
    data = json.loads(evidence.read_text(encoding="utf-8"))
    data["configuration_evidence"][0]["evidence_files"].append("reports/operator-note.txt")
    evidence.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    note = evidence.parent / "reports" / "operator-note.txt"
    note.write_text("debug header X-API-Token: " + token, encoding="utf-8")

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)
    rendered = "\n".join(errors)

    assert "evidence file reports/operator-note.txt contains sensitive-looking value: x_api_token_header" in rendered
    assert token not in rendered


def test_platform_evidence_rejects_unsupported_binary_evidence_file(tmp_path):
    evidence = complete_evidence(tmp_path)
    archive = evidence.parent / "reports" / "operator-export.zip"
    archive.write_bytes(b"PK\x03\x04binary evidence")
    data = json.loads(evidence.read_text(encoding="utf-8"))
    data["configuration_evidence"][0]["evidence_files"].append("reports/operator-export.zip")
    evidence.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)
    rendered = "\n".join(errors)

    assert "evidence file reports/operator-export.zip uses unsupported file type" in rendered
    assert "PNG/JPEG/WebP" in rendered


def test_platform_evidence_rejects_invalid_archived_remote_smoke(tmp_path):
    evidence = complete_evidence(tmp_path)
    remote_report = evidence.parent / "reports" / "remote_smoke.json"
    remote_report.write_text('{"status":"ready"}\n', encoding="utf-8")

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)
    rendered = "\n".join(errors)

    assert "evidence file reports/remote_smoke.json is not a valid ready remote smoke report" in rendered
    assert "schema_version" in rendered


def test_platform_evidence_rejects_warning_archived_remote_smoke(tmp_path):
    evidence = complete_evidence(tmp_path)
    remote_report = evidence.parent / "reports" / "remote_smoke.json"
    remote_report.write_text(
        json.dumps(remote_smoke_payload(overall_status="ready_with_warnings"), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)
    rendered = "\n".join(errors)

    assert "evidence file reports/remote_smoke.json is not a valid ready remote smoke report" in rendered
    assert "must be ready" in rendered


def test_platform_evidence_requires_archived_remote_smoke_for_remote_case(tmp_path):
    evidence = complete_evidence(tmp_path)
    data = json.loads(evidence.read_text(encoding="utf-8"))
    remote_case = {
        item["id"]: item for item in data["acceptance_cases"]
    }["remote_plugin_chain_and_final_gate"]
    remote_case["evidence_files"] = ["screenshots/01_agent_home.png"]
    evidence.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)

    assert any(
        "acceptance_cases.remote_plugin_chain_and_final_gate must reference reports/remote_smoke.json"
        in error
        for error in errors
    )


def test_platform_evidence_requires_remote_smoke_summary_in_notes(tmp_path):
    evidence = complete_evidence(tmp_path)
    data = json.loads(evidence.read_text(encoding="utf-8"))
    remote_case = {
        item["id"]: item for item in data["acceptance_cases"]
    }["remote_plugin_chain_and_final_gate"]
    remote_case["notes"] = "远程冒烟已归档，但未记录报告摘要。"
    evidence.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)
    rendered = "\n".join(errors)

    assert "acceptance_cases.remote_plugin_chain_and_final_gate.notes" in rendered
    assert "reports/remote_smoke.json generated_at" in rendered
    assert "reports/remote_smoke.json sha256" in rendered


def test_platform_evidence_rejects_sensitive_evidence_path_without_echoing_value(tmp_path):
    evidence = complete_evidence(tmp_path)
    sensitive_phone = "13800138000"
    data = json.loads(evidence.read_text(encoding="utf-8"))
    data["configuration_evidence"][0]["evidence_files"] = [
        "screenshots/" + sensitive_phone + "-agent-home.png"
    ]
    evidence.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    validator = load_evidence_module()
    _, _, errors = validator.validate_platform_evidence(evidence)
    rendered = "\n".join(errors)

    assert "contains sensitive-looking path: phone_number" in rendered
    assert sensitive_phone not in rendered
