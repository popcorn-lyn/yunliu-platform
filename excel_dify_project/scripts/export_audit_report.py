#!/usr/bin/env python3
"""Export a sanitized audit report from Zhifutong JSONL audit logs."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LOG_FILE = PROJECT_ROOT / "logs" / "audit.log"
DEFAULT_OUTPUT = Path("/tmp/zhifutong_audit_report.md")
DEFAULT_JSON_OUTPUT = Path("/tmp/zhifutong_audit_report.json")
DENIED_EVENTS = {"auth.failed", "rbac.denied", "download.denied"}

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from zhifutong.security import sanitize_audit_record  # noqa: E402


@dataclass(frozen=True)
class AuditIssue:
    severity: str
    code: str
    message: str
    count: int = 1

    def as_dict(self) -> dict[str, Any]:
        return {
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
            "count": self.count,
        }


def parse_timestamp(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return None


def safe_status_code(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def counter_items(counter: Counter, limit: int = 10) -> list[dict[str, Any]]:
    return [
        {"key": str(key), "count": int(count)}
        for key, count in counter.most_common(limit)
    ]


def load_sanitized_records(log_file: Path) -> tuple[list[dict[str, Any]], list[AuditIssue]]:
    if not log_file.exists():
        return [], [AuditIssue("warn", "audit_log_missing", f"audit log does not exist: {log_file}", 0)]

    records: list[dict[str, Any]] = []
    malformed_lines = 0
    for raw_line in log_file.read_text(encoding="utf-8").splitlines():
        if not raw_line.strip():
            continue
        try:
            record = json.loads(raw_line)
        except json.JSONDecodeError:
            malformed_lines += 1
            continue
        if isinstance(record, dict):
            records.append(sanitize_audit_record(record))
        else:
            malformed_lines += 1

    issues: list[AuditIssue] = []
    if malformed_lines:
        issues.append(
            AuditIssue(
                "warn",
                "malformed_audit_lines",
                "audit log contains lines that are not valid JSON objects",
                malformed_lines,
            )
        )
    return records, issues


def filter_records_by_window(records: list[dict[str, Any]], window_days: int, now: datetime | None = None) -> list[dict[str, Any]]:
    cutoff = (now or datetime.now()) - timedelta(days=window_days)
    filtered: list[dict[str, Any]] = []
    for record in records:
        timestamp = parse_timestamp(record.get("timestamp"))
        if timestamp is None:
            continue
        if timestamp >= cutoff:
            filtered.append(record)
    return filtered


def build_alerts(records: list[dict[str, Any]], existing_issues: list[AuditIssue]) -> list[AuditIssue]:
    alerts = list(existing_issues)
    denied_count = sum(
        1
        for record in records
        if record.get("event") in DENIED_EVENTS or safe_status_code(record.get("status_code")) in {401, 403}
    )
    server_error_count = sum(1 for record in records if safe_status_code(record.get("status_code")) >= 500)
    missing_request_id_count = sum(1 for record in records if not record.get("request_id"))

    if denied_count:
        alerts.append(
            AuditIssue(
                "warn",
                "denied_events_present",
                "authentication, RBAC, or download denial events were observed",
                denied_count,
            )
        )
    if server_error_count:
        alerts.append(
            AuditIssue(
                "error",
                "server_errors_present",
                "HTTP 5xx audit events were observed",
                server_error_count,
            )
        )
    if missing_request_id_count:
        alerts.append(
            AuditIssue(
                "warn",
                "missing_request_id",
                "audit events without request_id were observed",
                missing_request_id_count,
            )
        )
    return alerts


def build_audit_report(log_file: Path, window_days: int, now: datetime | None = None) -> dict[str, Any]:
    all_records, issues = load_sanitized_records(log_file)
    records = filter_records_by_window(all_records, window_days, now=now)
    timestamps = [record.get("timestamp") for record in records if record.get("timestamp")]
    event_counter = Counter(record.get("event", "unknown") for record in records)
    status_counter = Counter(str(record.get("status_code", "none")) for record in records)
    actor_counter = Counter(record.get("actor", "unknown") for record in records)
    role_counter = Counter(record.get("role", "unknown") for record in records)
    path_counter = Counter(record.get("path", "none") for record in records)
    denied_counter = Counter(
        record.get("event", "unknown")
        for record in records
        if record.get("event") in DENIED_EVENTS or safe_status_code(record.get("status_code")) in {401, 403}
    )
    alerts = build_alerts(records, issues)
    overall_status = "alert" if any(alert.severity == "error" for alert in alerts) else "ready_with_warnings" if alerts else "ready"

    return {
        "schema_version": "zhifutong.audit_report.v1",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "log_file": str(log_file),
        "window_days": window_days,
        "overall_status": overall_status,
        "total_events": len(records),
        "source_event_count": len(all_records),
        "earliest_timestamp": min(timestamps) if timestamps else None,
        "latest_timestamp": max(timestamps) if timestamps else None,
        "by_event": counter_items(event_counter),
        "by_status_code": counter_items(status_counter),
        "by_actor": counter_items(actor_counter),
        "by_role": counter_items(role_counter),
        "top_paths": counter_items(path_counter),
        "denied_events": counter_items(denied_counter),
        "alerts": [alert.as_dict() for alert in alerts],
    }


def markdown_table(headers: list[str], rows: list[list[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(value) for value in row) + " |")
    return "\n".join(lines)


def render_counter_section(title: str, rows: list[dict[str, Any]]) -> str:
    if not rows:
        return f"## {title}\n\n无记录。"
    return "## " + title + "\n\n" + markdown_table(["项目", "数量"], [[row["key"], row["count"]] for row in rows])


def render_markdown_report(report: dict[str, Any]) -> str:
    alert_rows = [
        [item["severity"], item["code"], item["count"], item["message"]]
        for item in report["alerts"]
    ]
    alerts = (
        markdown_table(["级别", "代码", "数量", "说明"], alert_rows)
        if alert_rows
        else "无告警。"
    )
    sections = [
        "# 智服通审计摘要报表",
        markdown_table(
            ["字段", "值"],
            [
                ["状态", report["overall_status"]],
                ["窗口天数", report["window_days"]],
                ["窗口内事件数", report["total_events"]],
                ["源日志事件数", report["source_event_count"]],
                ["最早事件", report["earliest_timestamp"] or "-"],
                ["最新事件", report["latest_timestamp"] or "-"],
                ["日志文件", report["log_file"]],
            ],
        ),
        "## 告警\n\n" + alerts,
        render_counter_section("事件类型", report["by_event"]),
        render_counter_section("状态码", report["by_status_code"]),
        render_counter_section("Actor", report["by_actor"]),
        render_counter_section("角色", report["by_role"]),
        render_counter_section("路径", report["top_paths"]),
        render_counter_section("拒绝类事件", report["denied_events"]),
        "## 隐私说明\n\n本报表只输出脱敏后的聚合计数，不包含原始 Excel 明细、咨询问题全文、token、Cookie 或上传原始文件名。",
    ]
    return "\n\n".join(sections) + "\n"


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Export a sanitized Zhifutong audit report.")
    parser.add_argument("--log-file", type=Path, default=DEFAULT_LOG_FILE, help="Path to JSONL audit log.")
    parser.add_argument("--window-days", type=int, default=7, help="Audit window in days.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Markdown report path.")
    parser.add_argument("--json-output", type=Path, default=DEFAULT_JSON_OUTPUT, help="JSON report path.")
    parser.add_argument("--fail-on-alert", action="store_true", help="Exit non-zero when any alert is present.")
    args = parser.parse_args()

    window_days = max(1, min(args.window_days, 90))
    report = build_audit_report(args.log_file, window_days)
    write_text(args.output, render_markdown_report(report))
    write_text(args.json_output, json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n")

    print(f"Audit report written: {args.output}")
    print(f"Audit report JSON written: {args.json_output}")
    print(f"Overall status: {report['overall_status']}")
    if args.fail_on_alert and report["alerts"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
