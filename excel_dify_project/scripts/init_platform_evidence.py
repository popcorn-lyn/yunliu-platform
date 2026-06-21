#!/usr/bin/env python3
"""Initialize a local platform evidence package from the checked template."""

from __future__ import annotations

import argparse
import ipaddress
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
DEFAULT_TEMPLATE = REPO_ROOT / "docs" / "platform" / "evidence_template.json"
DEFAULT_OUTPUT = REPO_ROOT / "platform_evidence" / "evidence.json"
FUTURE_TIMESTAMP_SKEW = timedelta(minutes=5)
PLACEHOLDER_BACKEND_BASE_URL_MARKERS = ("example", "placeholder", "replace")
LOCAL_ONLY_HOSTS = {"localhost", "0.0.0.0", "::", "::1"}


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


def load_template(path: Path = DEFAULT_TEMPLATE) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def iter_evidence_items(data: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    items: list[tuple[str, dict[str, Any]]] = []
    for section_name in ("configuration_evidence", "acceptance_cases"):
        for item in data.get(section_name, []):
            if isinstance(item, dict):
                items.append((section_name, item))
    return items


def validate_configured_at(value: str) -> None:
    text = value.strip()
    if not text:
        return
    try:
        configured_at = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("configured_at must be an ISO-8601 timestamp") from exc
    if configured_at.tzinfo is None or configured_at.utcoffset() is None:
        raise ValueError("configured_at must include a timezone offset")
    if configured_at > datetime.now(timezone.utc) + FUTURE_TIMESTAMP_SKEW:
        raise ValueError("configured_at must not be in the future")


def is_local_only_host(host: str) -> bool:
    normalized = host.strip().lower()
    if normalized in LOCAL_ONLY_HOSTS:
        return True
    try:
        address = ipaddress.ip_address(normalized)
    except ValueError:
        return False
    return address.is_loopback or address.is_unspecified or address.is_link_local


def validate_backend_base_url(value: str) -> None:
    text = value.strip()
    if not text:
        return
    parsed = urlparse(text)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("backend_base_url must be an absolute HTTPS URL")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("backend_base_url must not contain credentials, query strings, or fragments")
    if is_local_only_host(parsed.hostname or ""):
        raise ValueError("backend_base_url must not point to localhost or loopback addresses")
    host = (parsed.hostname or "").lower()
    placeholder_scope = f"{host}{parsed.path}".lower()
    if (
        "<" in text
        or ">" in text
        or any(ord(char) > 127 for char in host)
        or host.startswith("your-")
        or any(
            marker in placeholder_scope for marker in PLACEHOLDER_BACKEND_BASE_URL_MARKERS
        )
    ):
        raise ValueError("backend_base_url must be a real backend URL, not a placeholder")


def build_screenshot_manifest(data: dict[str, Any], evidence_path: Path) -> str:
    generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    rows = [
        "# 智服通平台证据截图清单",
        "",
        f"- 生成时间：`{generated_at}`",
        f"- 证据 JSON：`{evidence_path.name}`",
        "- 截图目录：`screenshots/`",
        "- 报告目录：`reports/`",
        "",
        "截图或归档报告前请先确认没有 token、身份密钥、签名 header、手机号、身份证号、邮箱、真实学生姓名、成员隐私或非公开材料。",
        "最终提交前还需回填 `agent.platform_app_id`、`agent.backend_base_url`、`agent.configured_by`、带时区且不能是未来时间的 `agent.configured_at`，并确认 `agent.repo_commit` 是当前 Git HEAD。",
        "",
        "| 类型 | ID | 文件名 | 要证明什么 |",
        "| --- | --- | --- | --- |",
    ]
    for section_name, item in iter_evidence_items(data):
        item_type = "配置证据" if section_name == "configuration_evidence" else "验收用例"
        label = item.get("label") or item.get("expected") or item.get("input") or ""
        evidence_files = item.get("evidence_files", [])
        for relative_path in evidence_files:
            rows.append(
                f"| {item_type} | `{item.get('id', '')}` | `{relative_path}` | {label} |"
            )
    rows.extend(
        [
            "",
            "完成截图后，把对应条目的 `status` 改为 `passed`，补充必要 `notes`，并把",
            "`security_confirmations` 全部确认成 `true` 后运行：",
            "",
            "```bash",
            "cd excel_dify_project",
            "./scripts/validate_platform_evidence.py ../platform_evidence/evidence.json",
            "```",
        ]
    )
    return "\n".join(rows) + "\n"


def init_evidence_package(
    output: Path = DEFAULT_OUTPUT,
    *,
    template: Path = DEFAULT_TEMPLATE,
    platform_app_id: str = "",
    backend_base_url: str = "",
    configured_by: str = "",
    configured_at: str = "",
    repo_commit: str | None = None,
    force: bool = False,
) -> dict[str, Path]:
    output = output.expanduser()
    evidence_dir = output.parent
    screenshots_dir = evidence_dir / "screenshots"
    reports_dir = evidence_dir / "reports"
    manifest_path = evidence_dir / "screenshot_manifest.md"

    if output.exists() and not force:
        raise FileExistsError(f"{output} already exists; use --force to overwrite")

    data = load_template(template)
    agent = data.setdefault("agent", {})
    validate_configured_at(configured_at)
    validate_backend_base_url(backend_base_url)
    if platform_app_id:
        agent["platform_app_id"] = platform_app_id
    if backend_base_url:
        agent["backend_base_url"] = backend_base_url
    if configured_by:
        agent["configured_by"] = configured_by
    if configured_at:
        agent["configured_at"] = configured_at
    agent["repo_commit"] = repo_commit if repo_commit is not None else git_short_sha()

    evidence_dir.mkdir(parents=True, exist_ok=True)
    screenshots_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    manifest_path.write_text(build_screenshot_manifest(data, output), encoding="utf-8")

    return {
        "evidence": output,
        "screenshots": screenshots_dir,
        "reports": reports_dir,
        "manifest": manifest_path,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Initialize a Zhifutong platform evidence package.")
    parser.add_argument("--template", type=Path, default=DEFAULT_TEMPLATE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--platform-app-id", default="")
    parser.add_argument("--backend-base-url", default="")
    parser.add_argument("--configured-by", default="")
    parser.add_argument("--configured-at", default="")
    parser.add_argument("--repo-commit", default=None)
    parser.add_argument("--force", action="store_true", help="Overwrite an existing evidence.json.")
    args = parser.parse_args()

    try:
        paths = init_evidence_package(
            args.output,
            template=args.template,
            platform_app_id=args.platform_app_id,
            backend_base_url=args.backend_base_url,
            configured_by=args.configured_by,
            configured_at=args.configured_at,
            repo_commit=args.repo_commit,
            force=args.force,
        )
    except Exception as exc:
        print(f"platform evidence scaffold failed: {exc}", file=sys.stderr)
        return 1

    print("Platform evidence scaffold written:")
    for label in ("evidence", "screenshots", "reports", "manifest"):
        print(f"- {label}: {paths[label]}")
    print("Next: capture real platform screenshots, mark statuses passed, then run validate_platform_evidence.py.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
