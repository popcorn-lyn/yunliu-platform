#!/usr/bin/env python3
"""Generate a platform evidence gap report for Zhifutong."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
DEFAULT_EVIDENCE = REPO_ROOT / "platform_evidence" / "evidence.json"
DEFAULT_TEMPLATE = REPO_ROOT / "docs" / "platform" / "evidence_template.json"
DEFAULT_OUTPUT = Path("/tmp/zhifutong_platform_evidence_gap_report.md")

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.validate_platform_evidence import (  # noqa: E402
    REQUIRED_ACCEPTANCE_CASE_IDS,
    REQUIRED_CONFIGURATION_IDS,
    REQUIRED_SECURITY_CONFIRMATIONS,
    validate_platform_evidence,
)


STATUS_LABELS = {
    "passed": "已完成",
    "pending": "待完成",
    "blocked": "受阻",
    "not_applicable": "不适用",
    "missing": "缺失",
    "unknown": "未知",
}

SECURITY_LABELS = {
    "team_only_permissions": "平台权限仅团队成员可见",
    "api_token_stored_as_secret": "API token 存在平台 Secret",
    "screenshots_redacted": "截图已脱敏",
    "sample_data_only": "仅使用脱敏样例数据",
    "no_sensitive_logs": "日志不保留敏感原文",
    "knowledge_base_desensitized": "知识库资料已脱敏",
}
AGENT_FIELD_LABELS = {
    "platform_url": "大工智能体平台地址",
    "backend_base_url": "平台插件实际调用的后端地址",
    "platform_app_id": "真实智能体 ID",
    "configured_by": "配置负责人或团队标识",
    "configured_at": "配置完成时间",
    "repo_commit": "对应仓库提交",
}
PLACEHOLDER_MARKERS = ("todo", "pending", "replace", "placeholder", "example")


def load_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise RuntimeError(f"{path} root must be an object")
    return data


def choose_evidence_source(evidence_path: Path, template_path: Path) -> tuple[Path, str]:
    if evidence_path.is_file():
        return evidence_path, "evidence"
    if template_path.is_file():
        return template_path, "template"
    raise FileNotFoundError(f"neither evidence nor template exists: {evidence_path}, {template_path}")


def item_map(data: dict[str, Any], section_name: str) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for item in data.get(section_name, []):
        if isinstance(item, dict) and isinstance(item.get("id"), str):
            result[item["id"]] = item
    return result


def file_state(base_dir: Path, relative_path: str) -> str:
    path = Path(relative_path)
    if path.is_absolute():
        return "绝对路径无效"
    candidate = (base_dir / path).resolve()
    try:
        candidate.relative_to(base_dir.resolve())
    except ValueError:
        return "路径逃逸"
    return "存在" if candidate.is_file() else "待补证据"


def is_placeholder_text(value: str) -> bool:
    normalized = value.strip().lower()
    return (
        not normalized
        or normalized.startswith("<")
        or normalized.startswith("${")
        or normalized.startswith("{{")
        or normalized in {"tbd", "n/a", "na", "none", "null", "-"}
        or any(marker in normalized for marker in PLACEHOLDER_MARKERS)
    )


def agent_metadata_rows(data: dict[str, Any]) -> list[dict[str, Any]]:
    agent = data.get("agent")
    if not isinstance(agent, dict):
        agent = {}
    rows: list[dict[str, Any]] = []
    for field, label in AGENT_FIELD_LABELS.items():
        value = str(agent.get(field, "")).strip()
        status = "pending" if is_placeholder_text(value) else "passed"
        rows.append(
            {
                "id": field,
                "label": label,
                "status": status,
                "value": value,
                "next_action": "已填写，最终提交前再校验。" if status == "passed" else "回填真实值。",
            }
        )
    return rows


def evidence_rows(
    data: dict[str, Any],
    section_name: str,
    required_ids: set[str],
    base_dir: Path,
) -> list[dict[str, Any]]:
    items = item_map(data, section_name)
    rows: list[dict[str, Any]] = []
    for item_id in sorted(required_ids):
        item = items.get(item_id)
        if not item:
            rows.append(
                {
                    "id": item_id,
                    "label": "",
                    "status": "missing",
                    "evidence_files": [],
                    "file_states": [],
                    "next_action": "补充证据条目。",
                }
            )
            continue

        status = str(item.get("status", "unknown"))
        evidence_files = [str(path) for path in item.get("evidence_files", []) if isinstance(path, str)]
        file_states = [file_state(base_dir, path) for path in evidence_files]
        label = item.get("label") or item.get("expected") or item.get("input") or ""
        if status == "passed" and all(state == "存在" for state in file_states):
            next_action = "保持证据文件脱敏，最终提交前再校验。"
        elif status == "blocked":
            next_action = "记录阻塞原因，补齐配置或截图后再改为 passed。"
        elif status == "not_applicable":
            next_action = "确认不适用理由已写入 notes。"
        else:
            next_action = "在真实平台完成配置/用例，保存证据文件后将 status 改为 passed。"

        rows.append(
            {
                "id": item_id,
                "label": label,
                "status": status,
                "evidence_files": evidence_files,
                "file_states": file_states,
                "next_action": next_action,
            }
        )
    return rows


def security_rows(data: dict[str, Any]) -> list[dict[str, Any]]:
    confirmations = data.get("security_confirmations", {})
    if not isinstance(confirmations, dict):
        confirmations = {}
    rows: list[dict[str, Any]] = []
    for key in sorted(REQUIRED_SECURITY_CONFIRMATIONS):
        confirmed = confirmations.get(key)
        rows.append(
            {
                "id": key,
                "label": SECURITY_LABELS.get(key, key),
                "status": "passed" if confirmed is True else "pending",
                "confirmed": confirmed is True,
                "next_action": "已确认。" if confirmed is True else "人工确认后改为 true。",
            }
        )
    return rows


def count_status(rows: list[dict[str, Any]]) -> dict[str, int]:
    counts = {"passed": 0, "pending": 0, "blocked": 0, "not_applicable": 0, "missing": 0, "unknown": 0}
    for row in rows:
        status = row.get("status")
        counts[status if status in counts else "unknown"] += 1
    return counts


def section_summary(rows: list[dict[str, Any]]) -> dict[str, int]:
    counts = count_status(rows)
    counts["total"] = len(rows)
    return counts


def determine_overall_status(
    agent_rows: list[dict[str, Any]],
    config_rows: list[dict[str, Any]],
    acceptance_rows: list[dict[str, Any]],
    secure_rows: list[dict[str, Any]],
    validation_errors: list[str],
) -> str:
    if validation_errors:
        return "failed"
    all_rows = [*agent_rows, *config_rows, *acceptance_rows, *secure_rows]
    statuses = {row["status"] for row in all_rows}
    if "blocked" in statuses:
        return "blocked"
    if statuses <= {"passed"}:
        return "ready"
    return "pending"


def build_gap_report(
    evidence_path: Path = DEFAULT_EVIDENCE,
    *,
    template_path: Path = DEFAULT_TEMPLATE,
) -> dict[str, Any]:
    source_path, source_type = choose_evidence_source(evidence_path, template_path)
    data = load_json(source_path)
    _, _, validation_errors = validate_platform_evidence(source_path, allow_pending=True)
    base_dir = source_path.parent

    config_rows = evidence_rows(data, "configuration_evidence", REQUIRED_CONFIGURATION_IDS, base_dir)
    acceptance_rows = evidence_rows(data, "acceptance_cases", REQUIRED_ACCEPTANCE_CASE_IDS, base_dir)
    secure_rows = security_rows(data)
    agent_rows = agent_metadata_rows(data)
    overall_status = determine_overall_status(agent_rows, config_rows, acceptance_rows, secure_rows, validation_errors)

    return {
        "schema_version": "zhifutong.platform_evidence_gap_report.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "overall_status": overall_status,
        "source_type": source_type,
        "source_path": str(source_path),
        "expected_evidence_path": str(evidence_path),
        "validation_errors": validation_errors,
        "summaries": {
            "agent_metadata": section_summary(agent_rows),
            "configuration_evidence": section_summary(config_rows),
            "acceptance_cases": section_summary(acceptance_rows),
            "security_confirmations": section_summary(secure_rows),
        },
        "agent_metadata": agent_rows,
        "configuration_evidence": config_rows,
        "acceptance_cases": acceptance_rows,
        "security_confirmations": secure_rows,
    }


def md_escape(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", "<br>")


def markdown_table(headers: list[str], rows: list[list[object]]) -> str:
    output = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        output.append("| " + " | ".join(md_escape(cell) for cell in row) + " |")
    return "\n".join(output)


def render_summary_table(report: dict[str, Any]) -> str:
    rows = []
    labels = {
        "configuration_evidence": "配置证据",
        "acceptance_cases": "验收用例",
        "security_confirmations": "安全确认",
        "agent_metadata": "智能体元数据",
    }
    for section_id, summary in report["summaries"].items():
        rows.append(
            [
                labels.get(section_id, section_id),
                summary["passed"],
                summary["pending"],
                summary["blocked"],
                summary["not_applicable"],
                summary["missing"],
                summary["total"],
            ]
        )
    return markdown_table(["类别", "已完成", "待完成", "受阻", "不适用", "缺失", "总数"], rows)


def render_evidence_section(title: str, rows: list[dict[str, Any]]) -> str:
    actionable = [
        row
        for row in rows
        if row["status"] != "passed" or any(state != "存在" for state in row.get("file_states", []))
    ]
    if not actionable:
        return f"## {title}\n\n无待补项。"

    table_rows = []
    for row in actionable:
        files = ", ".join(row.get("evidence_files", [])) or "待补文件路径"
        states = ", ".join(row.get("file_states", [])) or "待补"
        table_rows.append(
            [
                row["id"],
                row.get("label", ""),
                STATUS_LABELS.get(row["status"], row["status"]),
                files,
                states,
                row["next_action"],
            ]
        )
    return "\n".join(
        [
            f"## {title}",
            "",
            markdown_table(["ID", "要证明什么", "状态", "证据文件", "文件状态", "下一步"], table_rows),
        ]
    )


def render_agent_metadata_section(rows: list[dict[str, Any]]) -> str:
    actionable = [row for row in rows if row["status"] != "passed"]
    if not actionable:
        return "## 智能体元数据待补\n\n无待补项。"
    return "\n".join(
        [
            "## 智能体元数据待补",
            "",
            markdown_table(
                ["字段", "含义", "状态", "当前值", "下一步"],
                [
                    [
                        row["id"],
                        row["label"],
                        STATUS_LABELS.get(row["status"], row["status"]),
                        row.get("value", ""),
                        row["next_action"],
                    ]
                    for row in actionable
                ],
            ),
        ]
    )


def render_security_section(rows: list[dict[str, Any]]) -> str:
    actionable = [row for row in rows if row["status"] != "passed"]
    if not actionable:
        return "## 安全确认待补\n\n无待补项。"
    return "\n".join(
        [
            "## 安全确认待补",
            "",
            markdown_table(
                ["ID", "确认项", "状态", "下一步"],
                [
                    [
                        row["id"],
                        row["label"],
                        STATUS_LABELS.get(row["status"], row["status"]),
                        row["next_action"],
                    ]
                    for row in actionable
                ],
            ),
        ]
    )


def render_validation_errors(errors: list[str]) -> str:
    if not errors:
        return "## 结构校验\n\n证据 JSON 结构可读取。"
    return "\n".join(["## 结构校验", "", *[f"- {error}" for error in errors]])


def render_markdown(report: dict[str, Any]) -> str:
    source_note = (
        "尚未发现实际证据包，当前报告基于模板生成。"
        if report["source_type"] == "template"
        else "当前报告基于实际证据包生成。"
    )
    return "\n\n".join(
        [
            "# 智服通平台证据缺口报告",
            "\n".join(
                [
                    f"- 生成时间：`{report['generated_at']}`",
                    f"- 总体状态：`{report['overall_status']}`",
                    f"- 来源：`{report['source_path']}`",
                    f"- 目标证据包：`{report['expected_evidence_path']}`",
                    f"- 说明：{source_note}",
                ]
            ),
            render_summary_table(report),
            render_agent_metadata_section(report["agent_metadata"]),
            render_evidence_section("配置证据待补", report["configuration_evidence"]),
            render_evidence_section("验收用例待补", report["acceptance_cases"]),
            render_security_section(report["security_confirmations"]),
            render_validation_errors(report["validation_errors"]),
            "\n".join(
                [
                    "## 完成后运行",
                    "",
                    "```bash",
                    "cd excel_dify_project",
                    "./scripts/remote_platform_smoke.py --base-url <https-backend-url> --token-env ZHIFUTONG_API_TOKEN --identity-secret-env ZHIFUTONG_IDENTITY_CONTEXT_SECRET --output /tmp/zhifutong_remote_smoke.json",
                    "./scripts/record_remote_smoke_evidence.py --evidence ../platform_evidence/evidence.json --remote-smoke /tmp/zhifutong_remote_smoke.json --force",
                    "./scripts/validate_platform_evidence.py ../platform_evidence/evidence.json",
                    "./scripts/platform_readiness.py --evidence ../platform_evidence/evidence.json --remote-smoke ../platform_evidence/reports/remote_smoke.json --require-evidence --require-remote-smoke --require-clean --output /tmp/zhifutong_platform_readiness_final.json",
                    "./scripts/final_product_gate.py --evidence ../platform_evidence/evidence.json --remote-smoke ../platform_evidence/reports/remote_smoke.json --gate-output /tmp/zhifutong_final_product_gate.json",
                    "```",
                ]
            ),
        ]
    ) + "\n"


def write_report(report: dict[str, Any], output: Path) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render_markdown(report), encoding="utf-8")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a Zhifutong platform evidence gap report.")
    parser.add_argument("--evidence", type=Path, default=DEFAULT_EVIDENCE)
    parser.add_argument("--template", type=Path, default=DEFAULT_TEMPLATE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--fail-on-incomplete",
        action="store_true",
        help="Return a non-zero exit code unless the evidence package is ready.",
    )
    args = parser.parse_args()

    try:
        report = build_gap_report(args.evidence, template_path=args.template)
        write_report(report, args.output)
    except Exception as exc:
        print(f"platform evidence report failed: {exc}", file=sys.stderr)
        return 1

    print(f"Platform evidence gap report written: {args.output}")
    print(f"Overall status: {report['overall_status']}")
    if args.fail_on_incomplete and report["overall_status"] != "ready":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
