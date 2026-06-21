#!/usr/bin/env python3
"""Record a validated remote smoke report inside the platform evidence package."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
DEFAULT_EVIDENCE = REPO_ROOT / "platform_evidence" / "evidence.json"
DEFAULT_REMOTE_SMOKE = Path("/tmp/zhifutong_remote_smoke.json")
DEFAULT_TARGET = "reports/remote_smoke.json"
REMOTE_CASE_ID = "remote_plugin_chain_and_final_gate"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.build_release_package import file_sha256, validate_remote_smoke_report  # noqa: E402
from scripts.validate_platform_evidence import git_head_commit, validate_platform_evidence  # noqa: E402


def load_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{path} is invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError(f"{path} root must be a JSON object")
    return data


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def resolve_evidence_target(evidence_path: Path, target_relative: str) -> Path:
    target = Path(target_relative)
    if target.is_absolute():
        raise RuntimeError(f"target path must be relative to evidence directory: {target_relative}")
    base_dir = evidence_path.parent.resolve()
    resolved = (evidence_path.parent / target).resolve()
    if not resolved.is_relative_to(base_dir):
        raise RuntimeError(f"target path escapes evidence directory: {target_relative}")
    return resolved


def find_remote_case(evidence: dict[str, Any]) -> dict[str, Any]:
    cases = evidence.get("acceptance_cases")
    if not isinstance(cases, list):
        raise RuntimeError("evidence.acceptance_cases must be a list")
    for item in cases:
        if isinstance(item, dict) and item.get("id") == REMOTE_CASE_ID:
            return item
    raise RuntimeError(f"evidence acceptance case missing: {REMOTE_CASE_ID}")


def validate_evidence_repo_commit(evidence: dict[str, Any]) -> None:
    agent = evidence.get("agent")
    if not isinstance(agent, dict):
        raise RuntimeError("evidence.agent must be an object")
    repo_commit = str(agent.get("repo_commit", "")).strip()
    current_commit = git_head_commit()
    if not repo_commit:
        raise RuntimeError("agent.repo_commit is required before recording remote smoke evidence")
    if not current_commit:
        raise RuntimeError("current Git HEAD must be resolved before recording remote smoke evidence")
    if len(repo_commit) < 7 or not current_commit.startswith(repo_commit):
        raise RuntimeError("agent.repo_commit must match the current Git HEAD before recording remote smoke evidence")


def normalize_base_url(value: str) -> str:
    parsed = urlparse(value.strip())
    path = parsed.path.rstrip("/")
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}{path}"


def sync_evidence_backend_base_url(evidence: dict[str, Any], report: dict[str, Any]) -> str:
    agent = evidence.get("agent")
    if not isinstance(agent, dict):
        raise RuntimeError("evidence.agent must be an object")
    report_base_url = str(report.get("base_url", "")).strip()
    if not report_base_url:
        raise RuntimeError("remote smoke report base_url is required before recording evidence")

    evidence_base_url = str(agent.get("backend_base_url", "")).strip()
    if evidence_base_url and normalize_base_url(evidence_base_url) != normalize_base_url(report_base_url):
        raise RuntimeError("agent.backend_base_url must match remote smoke report base_url before recording evidence")
    agent["backend_base_url"] = report_base_url
    return report_base_url


def report_summary(report: dict[str, Any], *, report_sha256: str) -> str:
    return (
        f"远程冒烟已归档；overall_status={report.get('overall_status')}; "
        f"generated_at={report.get('generated_at', '')}; "
        f"check_count={len(report.get('checks', []))}; "
        f"base_url={report.get('base_url', '')}; sha256={report_sha256}"
    )


def copy_remote_report(source: Path, target: Path, *, force: bool) -> None:
    if target.exists() and not force:
        if target.read_bytes() == source.read_bytes():
            return
        raise FileExistsError(f"{target} already exists; use --force to overwrite")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def validate_canonical_target(target_relative: str) -> None:
    if target_relative != DEFAULT_TARGET:
        raise RuntimeError(
            f"remote smoke evidence target must be {DEFAULT_TARGET}; "
            "final evidence validation requires this canonical path"
        )


def record_remote_smoke_evidence(
    *,
    evidence_path: Path = DEFAULT_EVIDENCE,
    remote_smoke: Path = DEFAULT_REMOTE_SMOKE,
    target_relative: str = DEFAULT_TARGET,
    force: bool = False,
) -> dict[str, Any]:
    evidence_path = evidence_path.expanduser()
    remote_smoke = remote_smoke.expanduser()
    validate_canonical_target(target_relative)
    if not evidence_path.is_file():
        raise FileNotFoundError(f"evidence file not found: {evidence_path}")
    if not remote_smoke.is_file():
        raise FileNotFoundError(f"remote smoke report not found: {remote_smoke}")

    validate_remote_smoke_report(remote_smoke)
    report = load_json(remote_smoke)
    remote_smoke_sha256 = file_sha256(remote_smoke)

    evidence = load_json(evidence_path)
    _, _, pending_errors = validate_platform_evidence(evidence_path, allow_pending=True)
    if pending_errors:
        raise RuntimeError("evidence shape is invalid: " + "; ".join(pending_errors))
    validate_evidence_repo_commit(evidence)
    backend_base_url = sync_evidence_backend_base_url(evidence, report)

    target_path = resolve_evidence_target(evidence_path, target_relative)
    copy_remote_report(remote_smoke, target_path, force=force)

    remote_case = find_remote_case(evidence)
    evidence_files = remote_case.setdefault("evidence_files", [])
    if not isinstance(evidence_files, list):
        raise RuntimeError(f"{REMOTE_CASE_ID}.evidence_files must be a list")
    if target_relative not in evidence_files:
        evidence_files.append(target_relative)
    remote_case["status"] = "passed"
    remote_case["notes"] = report_summary(report, report_sha256=remote_smoke_sha256)

    write_json(evidence_path, evidence)
    _, evidence_files_after, errors = validate_platform_evidence(evidence_path, allow_pending=True)
    if errors:
        raise RuntimeError("updated evidence shape is invalid: " + "; ".join(errors))

    return {
        "evidence": str(evidence_path),
        "remote_smoke": str(remote_smoke),
        "target": str(target_path),
        "target_relative": target_relative,
        "remote_case_status": remote_case["status"],
        "remote_smoke_status": report.get("overall_status", ""),
        "remote_smoke_generated_at": report.get("generated_at", ""),
        "backend_base_url": backend_base_url,
        "remote_smoke_sha256": remote_smoke_sha256,
        "evidence_file_count": len(evidence_files_after),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Record a validated remote smoke report in platform evidence.")
    parser.add_argument("--evidence", type=Path, default=DEFAULT_EVIDENCE)
    parser.add_argument("--remote-smoke", type=Path, default=DEFAULT_REMOTE_SMOKE)
    parser.add_argument(
        "--target",
        default=DEFAULT_TARGET,
        help=f"Evidence-relative report path. Final evidence requires {DEFAULT_TARGET}.",
    )
    parser.add_argument("--force", action="store_true", help="Overwrite an existing archived report.")
    args = parser.parse_args()

    try:
        result = record_remote_smoke_evidence(
            evidence_path=args.evidence,
            remote_smoke=args.remote_smoke,
            target_relative=args.target,
            force=args.force,
        )
    except Exception as exc:
        print(f"record remote smoke evidence failed: {exc}", file=sys.stderr)
        return 1

    print("Remote smoke evidence recorded:")
    print(f"- evidence: {result['evidence']}")
    print(f"- target: {result['target']}")
    print(f"- remote smoke status: {result['remote_smoke_status']}")
    print(f"- remote smoke generated_at: {result['remote_smoke_generated_at']}")
    print(f"- backend base url: {result['backend_base_url']}")
    print(f"- remote smoke sha256: {result['remote_smoke_sha256']}")
    print(f"- remote case status: {result['remote_case_status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
