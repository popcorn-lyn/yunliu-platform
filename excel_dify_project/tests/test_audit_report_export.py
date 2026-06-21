import importlib.util
import json
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "export_audit_report.py"


def load_export_module():
    spec = importlib.util.spec_from_file_location("export_audit_report", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def append_event(log_path: Path, **record):
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def test_audit_report_export_sanitizes_and_aggregates_records(tmp_path):
    exporter = load_export_module()
    log_path = tmp_path / "audit.log"
    now = datetime(2026, 6, 21, 12, 0, 0)
    append_event(
        log_path,
        timestamp=(now - timedelta(hours=1)).isoformat(timespec="seconds"),
        event="consult.ask",
        request_id="req-001",
        status_code=200,
        actor="authenticated",
        role="consult_admin",
        method="POST",
        path="/consult/ask",
        metadata={
            "question": "学生张三，学号202612345678，手机号13800138000",
            "token": "secret-token",
            "source_count": 1,
        },
    )
    append_event(
        log_path,
        timestamp=(now - timedelta(minutes=30)).isoformat(timespec="seconds"),
        event="auth.failed",
        request_id="req-002",
        status_code=401,
        actor="token_invalid_or_missing",
        role="unknown",
        method="GET",
        path="/files",
        metadata={"reason": "missing"},
    )

    report = exporter.build_audit_report(log_path, window_days=7, now=now)
    markdown = exporter.render_markdown_report(report)
    serialized = json.dumps(report, ensure_ascii=False) + markdown

    assert report["overall_status"] == "ready_with_warnings"
    assert report["total_events"] == 2
    assert {"key": "consult.ask", "count": 1} in report["by_event"]
    assert {"key": "auth.failed", "count": 1} in report["denied_events"]
    assert any(alert["code"] == "denied_events_present" for alert in report["alerts"])
    assert "13800138000" not in serialized
    assert "202612345678" not in serialized
    assert "张三" not in serialized
    assert "secret-token" not in serialized


def test_audit_report_export_flags_5xx_and_malformed_lines(tmp_path):
    exporter = load_export_module()
    log_path = tmp_path / "audit.log"
    now = datetime(2026, 6, 21, 12, 0, 0)
    append_event(
        log_path,
        timestamp=now.isoformat(timespec="seconds"),
        event="excel.analyze.error",
        request_id="req-500",
        status_code=500,
        actor="authenticated",
        role="employment_admin",
        method="POST",
        path="/excel/analyze",
        metadata={"message": "public failure"},
    )
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write("{not-json}\n")

    report = exporter.build_audit_report(log_path, window_days=7, now=now)

    assert report["overall_status"] == "alert"
    assert any(alert["code"] == "server_errors_present" and alert["severity"] == "error" for alert in report["alerts"])
    assert any(alert["code"] == "malformed_audit_lines" for alert in report["alerts"])


def test_audit_report_export_cli_writes_markdown_and_json(tmp_path):
    log_path = tmp_path / "audit.log"
    append_event(
        log_path,
        timestamp=datetime.now().isoformat(timespec="seconds"),
        event="files.list",
        request_id="req-cli",
        status_code=200,
        actor="authenticated",
        role="employment_admin",
        method="GET",
        path="/files",
        metadata={"count": 0},
    )
    output_path = tmp_path / "report.md"
    json_output_path = tmp_path / "report.json"

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_PATH),
            "--log-file",
            str(log_path),
            "--output",
            str(output_path),
            "--json-output",
            str(json_output_path),
        ],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Audit report written" in result.stdout
    assert "# 智服通审计摘要报表" in output_path.read_text(encoding="utf-8")
    assert json.loads(json_output_path.read_text(encoding="utf-8"))["schema_version"] == "zhifutong.audit_report.v1"
