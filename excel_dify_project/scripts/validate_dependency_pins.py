#!/usr/bin/env python3
"""Validate that direct Python and frontend dependencies are pinned."""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FRONTEND_PACKAGE = PROJECT_ROOT / "frontend" / "package.json"
DEFAULT_FRONTEND_LOCK = PROJECT_ROOT / "frontend" / "package-lock.json"
DEFAULT_REQUIREMENTS = (
    PROJECT_ROOT / "requirements.txt",
    PROJECT_ROOT / "requirements-dev.txt",
)

PINNED_REQUIREMENT_RE = re.compile(
    r"^[A-Za-z0-9_.-]+(?:\[[A-Za-z0-9_,.-]+\])?==[A-Za-z0-9_.!+-]+$"
)
EXACT_NPM_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")


@dataclass(frozen=True)
class Finding:
    path: Path
    message: str
    line_number: int | None = None

    def format(self) -> str:
        location = str(self.path)
        if self.line_number is not None:
            location = f"{location}:{self.line_number}"
        return f"{location}: {self.message}"


def strip_inline_comment(line: str) -> str:
    in_quote: str | None = None
    escaped = False
    for index, char in enumerate(line):
        if escaped:
            escaped = False
            continue
        if char == "\\":
            escaped = True
            continue
        if char in {"'", '"'}:
            if in_quote == char:
                in_quote = None
            elif in_quote is None:
                in_quote = char
            continue
        if char == "#" and in_quote is None:
            return line[:index].strip()
    return line.strip()


def validate_requirements_file(path: Path) -> list[Finding]:
    findings: list[Finding] = []
    if not path.exists():
        return [Finding(path, "requirements file is missing")]

    for line_number, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = strip_inline_comment(raw_line)
        if not line:
            continue
        if line.startswith(("-r ", "--requirement ")):
            continue
        if line.startswith(("-", "--")):
            findings.append(Finding(path, "installer option is not allowed in pinned dependency files", line_number))
            continue
        if not PINNED_REQUIREMENT_RE.fullmatch(line):
            findings.append(Finding(path, f"dependency must use an exact == pin: {line}", line_number))

    return findings


def load_json(path: Path) -> tuple[dict[str, Any] | None, list[Finding]]:
    if not path.exists():
        return None, [Finding(path, "file is missing")]
    try:
        return json.loads(path.read_text(encoding="utf-8")), []
    except json.JSONDecodeError as exc:
        return None, [Finding(path, f"invalid JSON: {exc.msg}", exc.lineno)]


def package_sections(package: dict[str, Any]) -> dict[str, dict[str, str]]:
    sections: dict[str, dict[str, str]] = {}
    for section in ("dependencies", "devDependencies"):
        raw = package.get(section, {})
        sections[section] = raw if isinstance(raw, dict) else {}
    return sections


def validate_frontend_dependencies(package_path: Path, lock_path: Path) -> list[Finding]:
    package, findings = load_json(package_path)
    lock, lock_findings = load_json(lock_path)
    findings.extend(lock_findings)
    if package is None or lock is None:
        return findings

    root_lock = lock.get("packages", {}).get("", {})
    if not isinstance(root_lock, dict):
        findings.append(Finding(lock_path, "package-lock root package metadata is missing"))
        root_lock = {}

    locked_root_sections = package_sections(root_lock)
    locked_packages = lock.get("packages", {})
    if not isinstance(locked_packages, dict):
        findings.append(Finding(lock_path, "package-lock packages must be an object"))
        locked_packages = {}

    for section, dependencies in package_sections(package).items():
        for name, version in sorted(dependencies.items()):
            if not isinstance(version, str) or not EXACT_NPM_VERSION_RE.fullmatch(version):
                findings.append(Finding(package_path, f"{section}.{name} must use an exact semver pin"))
                continue

            locked_root_version = locked_root_sections.get(section, {}).get(name)
            if locked_root_version != version:
                findings.append(
                    Finding(
                        lock_path,
                        f"root lock {section}.{name} must match package.json pin {version}",
                    )
                )

            installed = locked_packages.get(f"node_modules/{name}", {})
            installed_version = installed.get("version") if isinstance(installed, dict) else None
            if installed_version != version:
                findings.append(
                    Finding(
                        lock_path,
                        f"locked node_modules/{name} version {installed_version!r} must match package.json pin {version}",
                    )
                )

    return findings


def validate_dependency_pins(
    requirements: tuple[Path, ...] = DEFAULT_REQUIREMENTS,
    package_path: Path = DEFAULT_FRONTEND_PACKAGE,
    lock_path: Path = DEFAULT_FRONTEND_LOCK,
) -> list[Finding]:
    findings: list[Finding] = []
    for path in requirements:
        findings.extend(validate_requirements_file(path))
    findings.extend(validate_frontend_dependencies(package_path, lock_path))
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate exact pins for Zhifutong direct dependencies.")
    parser.add_argument(
        "--requirements",
        type=Path,
        action="append",
        default=None,
        help="Requirements file to validate. Can be passed multiple times.",
    )
    parser.add_argument("--package-json", type=Path, default=DEFAULT_FRONTEND_PACKAGE)
    parser.add_argument("--package-lock", type=Path, default=DEFAULT_FRONTEND_LOCK)
    args = parser.parse_args()

    requirement_paths = tuple(args.requirements) if args.requirements else DEFAULT_REQUIREMENTS
    findings = validate_dependency_pins(requirement_paths, args.package_json, args.package_lock)
    if findings:
        print("Dependency pin validation failed:")
        for finding in findings:
            print(f"- {finding.format()}")
        return 1

    print("Dependency pin validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
