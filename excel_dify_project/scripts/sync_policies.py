#!/usr/bin/env python3
"""Create a governed policy-source sync plan and optionally stage public policy files."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Optional
from urllib.parse import unquote, urljoin, urlparse
from urllib.request import Request, urlopen


SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
REPO_ROOT = PROJECT_ROOT.parent
DEFAULT_TEMPLATE = REPO_ROOT / "docs" / "policy_sources.template.json"
DEFAULT_REAL_SOURCES = REPO_ROOT / "docs" / "policy_sources.json"
DEFAULT_TARGET_DIR = PROJECT_ROOT / "policies"
DEFAULT_MANIFEST_NAME = "policy_sync_manifest.json"
USER_AGENT = "ZhifutongPolicySync/1.0 (+https://chat.dlut.edu.cn/)"
SENSITIVE_PATTERNS = (
    re.compile(r"1[3-9]\d{9}"),
    re.compile(r"\b\d{17}[\dXx]\b"),
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    re.compile(r"(?i)(api[_-]?key|secret|token)\s*[:=]\s*[A-Za-z0-9._-]{16,}"),
)

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import validate_policy_sources as source_validator  # noqa: E402


@dataclass(frozen=True)
class Source:
    name: str
    list_url: str
    file_types: list[str]
    enabled: bool
    update_frequency: str
    access_requirement: str
    pii_policy: str
    note: str


class AnchorExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[dict[str, str]] = []
        self._current_href: Optional[str] = None
        self._current_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        if tag.lower() != "a":
            return
        attributes = {key.lower(): value or "" for key, value in attrs}
        href = attributes.get("href", "").strip()
        if not href:
            return
        self._current_href = href
        self._current_text = []
        self.links.append(
            {
                "href": href,
                "title": attributes.get("title", "").strip(),
                "text": "",
            }
        )

    def handle_data(self, data: str) -> None:
        if self._current_href:
            self._current_text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() != "a" or not self._current_href:
            return
        text = " ".join("".join(self._current_text).split())
        if text and self.links:
            self.links[-1]["text"] = text
        self._current_href = None
        self._current_text = []


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def choose_default_sources() -> Path:
    return DEFAULT_REAL_SOURCES if DEFAULT_REAL_SOURCES.exists() else DEFAULT_TEMPLATE


def read_sources(path: Path) -> list[Source]:
    data = json.loads(path.read_text(encoding="utf-8"))
    sources: list[Source] = []
    for item in data.get("sources", []):
        file_types = source_validator.first_value(item, "文件类型", "file_types") or []
        sources.append(
            Source(
                name=str(source_validator.first_value(item, "名称", "name") or "").strip(),
                list_url=str(source_validator.first_value(item, "列表页URL", "list_url") or "").strip(),
                file_types=[str(value).strip().lower() for value in file_types if str(value).strip()],
                enabled=bool(source_validator.first_value(item, "启用", "enabled")),
                update_frequency=str(
                    source_validator.first_value(item, "更新频率", "update_frequency") or ""
                ).strip().lower(),
                access_requirement=str(
                    source_validator.first_value(item, "访问要求", "access_requirement") or ""
                ).strip().lower(),
                pii_policy=str(source_validator.first_value(item, "个人信息规则", "pii_policy") or "").strip(),
                note=str(source_validator.first_value(item, "备注", "note") or "").strip(),
            )
        )
    return sources


def validate_sources(path: Path) -> list[str]:
    allow_placeholders = path.name.endswith(".template.json")
    return [
        finding.format()
        for finding in source_validator.validate_policy_sources(path, allow_placeholders=allow_placeholders)
    ]


def source_id(source: Source) -> str:
    host = urlparse(source.list_url).hostname or "source"
    base = re.sub(r"[^a-z0-9]+", "-", host.lower()).strip("-")
    digest = hashlib.sha256(f"{source.name}\n{source.list_url}".encode("utf-8")).hexdigest()[:8]
    return f"{base}-{digest}"


def source_status(source: Source, *, template_mode: bool) -> str:
    if template_mode:
        return "template_only"
    if not source.enabled:
        return "disabled"
    if source.access_requirement == "approved":
        return "ready_with_approval"
    return "ready"


def build_sync_plan(sources_path: Path, target_dir: Path) -> dict[str, Any]:
    findings = validate_sources(sources_path)
    if findings:
        return {
            "schema_version": "zhifutong.policy_sync_plan.v1",
            "generated_at": now_iso(),
            "overall_status": "invalid_sources",
            "sources_file": str(sources_path),
            "target_dir": str(target_dir),
            "findings": findings,
            "sources": [],
        }

    template_mode = sources_path.name.endswith(".template.json")
    sources = read_sources(sources_path)
    planned_sources = []
    enabled_count = 0
    for source in sources:
        sid = source_id(source)
        status = source_status(source, template_mode=template_mode)
        if source.enabled and not template_mode:
            enabled_count += 1
        planned_sources.append(
            {
                "id": sid,
                "name": source.name,
                "list_url": source.list_url,
                "enabled": source.enabled,
                "file_types": source.file_types,
                "update_frequency": source.update_frequency,
                "access_requirement": source.access_requirement,
                "pii_policy": source.pii_policy,
                "note": source.note,
                "target_dir": str(target_dir / sid),
                "status": status,
                "safeguards": [
                    "validate_policy_sources.py must pass before fetch",
                    "downloads are staged outside Git and are not imported into the active knowledge base",
                    "manual review is required before copying staged files into the platform knowledge base",
                    "existing consult knowledge files are never overwritten by this script",
                ],
                "next_action": (
                    "replace template source with a real HTTPS policy column"
                    if template_mode
                    else "fetch list page and stage newly discovered public policy files"
                    if source.enabled
                    else "enable this source when it is approved for sync"
                ),
            }
        )

    overall = "template_only" if template_mode else "ready" if enabled_count else "no_enabled_sources"
    return {
        "schema_version": "zhifutong.policy_sync_plan.v1",
        "generated_at": now_iso(),
        "overall_status": overall,
        "sources_file": str(sources_path),
        "target_dir": str(target_dir),
        "findings": [],
        "sources": planned_sources,
    }


def candidate_type(url: str, allowed_types: list[str]) -> Optional[str]:
    path = urlparse(url).path.lower()
    suffix = Path(path).suffix.lstrip(".")
    if suffix in allowed_types:
        return suffix
    if "html" in allowed_types and suffix in {"", "html", "htm", "shtml"}:
        return "html"
    return None


def extract_candidate_links(html: str, base_url: str, allowed_types: list[str]) -> list[dict[str, str]]:
    parser = AnchorExtractor()
    parser.feed(html)
    seen: set[str] = set()
    candidates: list[dict[str, str]] = []
    for link in parser.links:
        absolute = urljoin(base_url, link["href"])
        parsed = urlparse(absolute)
        if parsed.scheme not in {"https", "http"} or not parsed.netloc:
            continue
        file_type = candidate_type(absolute, allowed_types)
        if not file_type or absolute in seen:
            continue
        seen.add(absolute)
        candidates.append(
            {
                "url": absolute,
                "file_type": file_type,
                "title": link.get("title") or link.get("text") or Path(parsed.path).name or absolute,
            }
        )
    return candidates


def fetch_bytes(url: str, timeout: int, max_bytes: int) -> tuple[bytes, str]:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=timeout) as response:  # noqa: S310 - governed URLs are validated by policy source rules.
        content_type = response.headers.get("Content-Type", "")
        data = response.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError(f"response exceeds max bytes ({max_bytes})")
    return data, content_type


def has_sensitive_text(data: bytes) -> bool:
    for encoding in ("utf-8", "gb18030"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            text = ""
    if not text:
        return False
    return any(pattern.search(text) for pattern in SENSITIVE_PATTERNS)


def safe_filename(url: str, fallback_ext: str) -> str:
    name = unquote(Path(urlparse(url).path).name).strip()
    name = re.sub(r"[\\/:\*\?\"<>\|\s]+", "_", name)
    if not name:
        name = "policy"
    if "." not in name:
        name = f"{name}.{fallback_ext}"
    return name[:120]


def load_manifest(target_dir: Path) -> dict[str, Any]:
    path = target_dir / DEFAULT_MANIFEST_NAME
    if not path.exists():
        return {"schema_version": "zhifutong.policy_sync_manifest.v1", "files": []}
    return json.loads(path.read_text(encoding="utf-8"))


def save_manifest(target_dir: Path, manifest: dict[str, Any]) -> None:
    target_dir.mkdir(parents=True, exist_ok=True)
    (target_dir / DEFAULT_MANIFEST_NAME).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def stage_candidate(
    source: Source,
    candidate: dict[str, str],
    target_dir: Path,
    *,
    timeout: int,
    max_bytes: int,
) -> dict[str, Any]:
    data, content_type = fetch_bytes(candidate["url"], timeout=timeout, max_bytes=max_bytes)
    if has_sensitive_text(data):
        return {
            "url": candidate["url"],
            "status": "skipped_sensitive_pattern",
            "reason": "downloaded text contained phone, ID, email, token, or secret-like content",
        }

    sid = source_id(source)
    source_dir = target_dir / sid
    manifest = load_manifest(target_dir)
    sha256 = hashlib.sha256(data).hexdigest()
    for entry in manifest.get("files", []):
        if entry.get("sha256") == sha256:
            return {
                "url": candidate["url"],
                "status": "skipped_duplicate",
                "sha256": sha256,
                "path": entry.get("path"),
            }

    filename = f"{sha256[:12]}_{safe_filename(candidate['url'], candidate['file_type'])}"
    source_dir.mkdir(parents=True, exist_ok=True)
    output_path = source_dir / filename
    output_path.write_bytes(data)
    relative_path = output_path.relative_to(PROJECT_ROOT).as_posix()
    manifest.setdefault("files", []).append(
        {
            "source_id": sid,
            "source_name": source.name,
            "url": candidate["url"],
            "title": candidate.get("title", ""),
            "file_type": candidate["file_type"],
            "content_type": content_type,
            "size_bytes": len(data),
            "sha256": sha256,
            "path": relative_path,
            "fetched_at": now_iso(),
            "manual_review_required": True,
        }
    )
    save_manifest(target_dir, manifest)
    return {
        "url": candidate["url"],
        "status": "staged",
        "sha256": sha256,
        "path": relative_path,
        "size_bytes": len(data),
    }


def run_fetch(
    sources_path: Path,
    target_dir: Path,
    *,
    download: bool,
    timeout: int,
    max_bytes: int,
    max_files_per_source: int,
) -> dict[str, Any]:
    plan = build_sync_plan(sources_path, target_dir)
    if plan["overall_status"] in {"invalid_sources", "template_only"}:
        return plan

    sources = {source_id(source): source for source in read_sources(sources_path)}
    fetch_results = []
    for item in plan["sources"]:
        if item["status"] == "disabled":
            continue
        source = sources[item["id"]]
        result: dict[str, Any] = {
            "source_id": item["id"],
            "source_name": source.name,
            "list_url": source.list_url,
            "status": "pending",
            "candidates": [],
            "staged": [],
        }
        try:
            html_bytes, content_type = fetch_bytes(source.list_url, timeout=timeout, max_bytes=max_bytes)
            html = html_bytes.decode("utf-8", errors="replace")
            candidates = extract_candidate_links(html, source.list_url, source.file_types)[:max_files_per_source]
            result["status"] = "fetched"
            result["content_type"] = content_type
            result["candidates"] = candidates
            if download:
                result["staged"] = [
                    stage_candidate(source, candidate, target_dir, timeout=timeout, max_bytes=max_bytes)
                    for candidate in candidates
                ]
        except Exception as exc:  # noqa: BLE001 - report per-source fetch errors without hiding other sources.
            result["status"] = "fetch_failed"
            result["error"] = str(exc)
        fetch_results.append(result)

    plan["fetch_results"] = fetch_results
    if any(result["status"] == "fetch_failed" for result in fetch_results):
        plan["overall_status"] = "fetch_failed"
    elif download:
        plan["overall_status"] = "staged"
    else:
        plan["overall_status"] = "fetched"
    return plan


def write_markdown(report: dict[str, Any], path: Path) -> None:
    lines = [
        "# 智服通政策来源同步报告",
        "",
        f"- 状态：`{report['overall_status']}`",
        f"- 来源文件：`{report['sources_file']}`",
        f"- Staging 目录：`{report['target_dir']}`",
        f"- 生成时间：`{report['generated_at']}`",
        "",
        "## 来源计划",
        "",
    ]
    for source in report.get("sources", []):
        lines.extend(
            [
                f"### {source['name']}",
                "",
                f"- 状态：`{source['status']}`",
                f"- URL：{source['list_url']}",
                f"- 文件类型：{', '.join(source['file_types'])}",
                f"- 频率：`{source['update_frequency']}`",
                f"- Staging：`{source['target_dir']}`",
                f"- 下一步：{source['next_action']}",
                "",
            ]
        )
    if report.get("fetch_results"):
        lines.extend(["## 抓取结果", ""])
        for result in report["fetch_results"]:
            lines.extend(
                [
                    f"### {result['source_name']}",
                    "",
                    f"- 状态：`{result['status']}`",
                    f"- 候选文件数：{len(result.get('candidates', []))}",
                    f"- 已暂存：{len([item for item in result.get('staged', []) if item.get('status') == 'staged'])}",
                    "",
                ]
            )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Governed Zhifutong policy source sync helper.")
    parser.add_argument("--sources", type=Path, default=choose_default_sources(), help="Policy source JSON file.")
    parser.add_argument("--target-dir", type=Path, default=DEFAULT_TARGET_DIR, help="Staging directory for downloaded policy files.")
    parser.add_argument("--output", type=Path, default=None, help="Optional JSON report path.")
    parser.add_argument("--markdown-output", type=Path, default=None, help="Optional Markdown report path.")
    parser.add_argument("--fetch-list-pages", action="store_true", help="Fetch list pages and extract candidate policy links.")
    parser.add_argument("--download", action="store_true", help="Download candidate policy files into the staging directory.")
    parser.add_argument("--max-files-per-source", type=int, default=20, help="Candidate cap per source.")
    parser.add_argument("--timeout", type=int, default=20, help="Network timeout in seconds.")
    parser.add_argument("--max-bytes", type=int, default=20 * 1024 * 1024, help="Maximum bytes per fetched response.")
    args = parser.parse_args()

    if args.download and not args.fetch_list_pages:
        parser.error("--download requires --fetch-list-pages")

    if args.fetch_list_pages:
        report = run_fetch(
            args.sources,
            args.target_dir,
            download=args.download,
            timeout=args.timeout,
            max_bytes=args.max_bytes,
            max_files_per_source=args.max_files_per_source,
        )
    else:
        report = build_sync_plan(args.sources, args.target_dir)

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Policy sync report written: {args.output}")
    if args.markdown_output:
        write_markdown(report, args.markdown_output)
        print(f"Policy sync Markdown report written: {args.markdown_output}")

    print(f"Policy sync: {report['overall_status']}")
    for source in report.get("sources", []):
        print(f"- {source['name']}: {source['status']} -> {source['next_action']}")
    if report.get("findings"):
        for finding in report["findings"]:
            print(f"- {finding}", file=sys.stderr)
        return 1
    if report["overall_status"] == "fetch_failed":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
