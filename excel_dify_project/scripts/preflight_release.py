#!/usr/bin/env python3
"""Release preflight checks for files that are safe to publish.

The default mode scans Git-tracked files for high-risk paths and obvious secret
literals. Use ``--require-clean`` before a real release to also require a clean
working tree.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent

ALLOWED_TRACKED_PATHS = {
    "excel_dify_project/.env.example",
    "excel_dify_project/logs/.gitkeep",
    "excel_dify_project/outputs/.gitkeep",
}

FORBIDDEN_TRACKED_PATTERNS = [
    re.compile(r"(^|/)\.env($|\.)"),
    re.compile(r"(^|/)outputs/(?!\.gitkeep$)"),
    re.compile(r"(^|/)logs/(?!\.gitkeep$)"),
    re.compile(r"(^|/)policies/"),
    re.compile(r"(^|/)release/"),
    re.compile(r"(^|/)platform_evidence/"),
    re.compile(r"(^|/)(\.venv|__pycache__|\.pytest_cache|node_modules|data)($|/)"),
    re.compile(r"(^|/)consult_vectors\.npz$"),
    re.compile(r"\.(db|err|key|log|pem|sqlite)$", re.IGNORECASE),
]

SECRET_PATTERNS = [
    (
        "private key",
        re.compile(r"-----BEGIN (?:RSA |OPENSSH |EC |DSA |ENCRYPTED )?PRIVATE KEY-----"),
    ),
    ("aws access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github token", re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{36,}\b")),
    ("openai-style api key", re.compile(r"\bsk-[A-Za-z0-9]{32,}\b")),
    (
        "literal bearer token",
        re.compile(
            r"Authorization\s*:\s*Bearer\s+"
            r"(?!(?:<token>|\$\{|\{\{|expected-token|wrong-token|secret-token|replace-with-a-real-secret)\b)"
            r"[A-Za-z0-9._~+/=-]{16,}",
            re.IGNORECASE,
        ),
    ),
]

TEXT_SUFFIXES = {
    ".bat",
    ".css",
    ".dockerignore",
    ".env.example",
    ".gitignore",
    ".html",
    ".ini",
    ".js",
    ".json",
    ".md",
    ".mjs",
    ".php",
    ".py",
    ".sh",
    ".toml",
    ".txt",
    ".vue",
    ".yaml",
    ".yml",
}


@dataclass(frozen=True)
class Finding:
    path: str
    message: str


def run_git(args: list[str]) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        ["git", *args],
        cwd=REPO_ROOT,
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def git_tracked_files() -> list[str]:
    result = run_git(["ls-files", "-z"])
    if result.returncode != 0:
        raise RuntimeError(result.stderr.decode("utf-8", errors="replace").strip())
    return [item for item in result.stdout.decode("utf-8", errors="replace").split("\0") if item]


def git_status_lines() -> list[str]:
    result = run_git(["status", "--porcelain"])
    if result.returncode != 0:
        raise RuntimeError(result.stderr.decode("utf-8", errors="replace").strip())
    return [line for line in result.stdout.decode("utf-8", errors="replace").splitlines() if line]


def is_forbidden_tracked_path(path: str) -> bool:
    if path in ALLOWED_TRACKED_PATHS:
        return False
    return any(pattern.search(path) for pattern in FORBIDDEN_TRACKED_PATTERNS)


def find_forbidden_tracked_paths(paths: Iterable[str]) -> list[Finding]:
    return [
        Finding(path, "tracked file is a runtime artifact, local config, cache, or secret material")
        for path in paths
        if is_forbidden_tracked_path(path)
    ]


def should_scan_text(path: Path) -> bool:
    if path.name in {"Dockerfile"}:
        return True
    return path.suffix.lower() in TEXT_SUFFIXES


def scan_text_for_secrets(path: str, text: str) -> list[Finding]:
    findings: list[Finding] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        for label, pattern in SECRET_PATTERNS:
            if pattern.search(line):
                findings.append(Finding(f"{path}:{line_number}", f"possible {label} literal"))
    return findings


def scan_tracked_file_contents(paths: Iterable[str]) -> list[Finding]:
    findings: list[Finding] = []
    for path in paths:
        absolute_path = REPO_ROOT / path
        if not absolute_path.exists() or not absolute_path.is_file():
            continue
        if not should_scan_text(absolute_path):
            continue
        try:
            text = absolute_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        findings.extend(scan_text_for_secrets(path, text))
    return findings


def build_findings(require_clean: bool) -> list[Finding]:
    tracked_paths = git_tracked_files()
    findings = find_forbidden_tracked_paths(tracked_paths)
    findings.extend(scan_tracked_file_contents(tracked_paths))

    if require_clean:
        status_lines = git_status_lines()
        findings.extend(
            Finding("git status", f"working tree is not clean: {line}") for line in status_lines
        )

    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Zhifutong release preflight checks.")
    parser.add_argument(
        "--require-clean",
        action="store_true",
        help="Fail when git status contains uncommitted, deleted, or untracked files.",
    )
    args = parser.parse_args()

    try:
        findings = build_findings(require_clean=args.require_clean)
    except RuntimeError as exc:
        print(f"release preflight failed to inspect git state: {exc}", file=sys.stderr)
        return 2

    if findings:
        print("Release preflight failed:")
        for finding in findings:
            print(f"- {finding.path}: {finding.message}")
        return 1

    clean_note = " with a clean working tree" if args.require_clean else ""
    print(f"Release preflight passed{clean_note}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
