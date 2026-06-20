#!/usr/bin/env python3
"""Build a curated Zhifutong release package from tracked safe files."""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
DEFAULT_MANIFEST = REPO_ROOT / "docs" / "release_manifest.json"
DEFAULT_RELEASE_DIR = REPO_ROOT / "release"
EVIDENCE_VALIDATOR = PROJECT_ROOT / "scripts" / "validate_platform_evidence.py"


def run_git(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=REPO_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def git_tracked_files() -> list[str]:
    result = run_git(["ls-files", "-z"])
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip())
    return [item for item in result.stdout.split("\0") if item]


def git_short_sha() -> str:
    result = run_git(["rev-parse", "--short", "HEAD"])
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip())
    return result.stdout.strip()


def run_preflight(require_clean: bool) -> None:
    cmd = [sys.executable, str(PROJECT_ROOT / "scripts" / "preflight_release.py")]
    if require_clean:
        cmd.append("--require-clean")
    result = subprocess.run(
        cmd,
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if result.returncode != 0:
        raise RuntimeError((result.stdout + result.stderr).strip())


def load_manifest(path: Path = DEFAULT_MANIFEST) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def has_any_prefix(path: str, prefixes: Iterable[str]) -> bool:
    return any(path.startswith(prefix) for prefix in prefixes)


def matches_any_glob(path: str, patterns: Iterable[str]) -> bool:
    return any(fnmatch.fnmatchcase(path, pattern) for pattern in patterns)


def select_release_files(tracked_files: Iterable[str], manifest: dict) -> list[str]:
    include_paths = set(manifest.get("include_paths", []))
    include_prefixes = tuple(manifest.get("include_prefixes", []))
    include_globs = tuple(manifest.get("include_globs", []))
    exclude_paths = set(manifest.get("exclude_paths", []))
    exclude_prefixes = tuple(manifest.get("exclude_prefixes", []))
    exclude_globs = tuple(manifest.get("exclude_globs", []))

    selected: list[str] = []
    for path in tracked_files:
        included = (
            path in include_paths
            or has_any_prefix(path, include_prefixes)
            or matches_any_glob(path, include_globs)
        )
        excluded = (
            path in exclude_paths
            or has_any_prefix(path, exclude_prefixes)
            or matches_any_glob(path, exclude_globs)
        )
        if included and not excluded:
            selected.append(path)

    missing_explicit = sorted(path for path in include_paths if path not in set(tracked_files))
    if missing_explicit:
        raise RuntimeError(
            "release manifest references missing tracked files: "
            + ", ".join(missing_explicit)
        )

    return sorted(dict.fromkeys(selected))


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def evidence_json_path(path: Path) -> Path:
    if path.is_dir():
        return path / "evidence.json"
    return path


def run_evidence_validation(evidence_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, str(EVIDENCE_VALIDATOR), str(evidence_path)],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if result.returncode != 0:
        raise RuntimeError((result.stdout + result.stderr).strip())


def resolve_evidence_file(base_dir: Path, relative_path: str) -> Path:
    candidate = Path(relative_path)
    if candidate.is_absolute():
        raise RuntimeError(f"evidence path must be relative: {relative_path}")

    resolved_base = base_dir.resolve()
    resolved_candidate = (base_dir / candidate).resolve()
    if not resolved_candidate.is_relative_to(resolved_base):
        raise RuntimeError(f"evidence path escapes evidence directory: {relative_path}")
    return resolved_candidate


def collect_platform_evidence_files(evidence_path: Path) -> list[tuple[Path, str]]:
    evidence_path = evidence_json_path(evidence_path)
    data = json.loads(evidence_path.read_text(encoding="utf-8"))
    base_dir = evidence_path.parent
    files: list[tuple[Path, str]] = [(evidence_path, "evidence.json")]

    for section_name in ("configuration_evidence", "acceptance_cases"):
        for item in data.get(section_name, []):
            for relative_path in item.get("evidence_files", []):
                source_path = resolve_evidence_file(base_dir, relative_path)
                files.append((source_path, relative_path))

    unique_files: dict[str, Path] = {}
    for source_path, relative_path in files:
        unique_files[relative_path] = source_path
    return [(source_path, relative_path) for relative_path, source_path in sorted(unique_files.items())]


def build_package_metadata(
    manifest: dict,
    files: list[str],
    package_root: str,
    evidence_files: list[tuple[Path, str]] | None = None,
) -> dict:
    evidence_files = evidence_files or []
    return {
        "package_name": manifest["package_name"],
        "version": manifest["version"],
        "git_commit": git_short_sha(),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "package_root": package_root,
        "file_count": len(files),
        "platform_evidence_included": bool(evidence_files),
        "platform_evidence_files": [relative_path for _, relative_path in evidence_files],
        "manual_review_materials_excluded": manifest.get("manual_review_materials", []),
        "files": [
            {
                "path": path,
                "sha256": file_sha256(REPO_ROOT / path),
            }
            for path in files
        ],
    }


def build_release_zip(
    manifest: dict,
    files: list[str],
    output_path: Path,
    evidence_files: list[tuple[Path, str]] | None = None,
) -> Path:
    package_root = f"{manifest['package_name']}/"
    evidence_files = evidence_files or []
    metadata = build_package_metadata(manifest, files, package_root.rstrip("/"), evidence_files)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(REPO_ROOT / path, package_root + path)
        for source_path, relative_path in evidence_files:
            archive.write(source_path, package_root + "platform_evidence/" + relative_path)
        archive.writestr(
            package_root + "RELEASE_CONTENTS.json",
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
        )

    return output_path


def default_output_path(manifest: dict) -> Path:
    return DEFAULT_RELEASE_DIR / f"{manifest['package_name']}-{git_short_sha()}.zip"


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the curated Zhifutong release package.")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument(
        "--allow-dirty",
        action="store_true",
        help="Do not require a clean working tree. Intended for local inspection only.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the selected file count and exit without writing a zip.",
    )
    parser.add_argument(
        "--evidence",
        type=Path,
        default=None,
        help="Optional platform evidence JSON or directory. Must pass validation first.",
    )
    args = parser.parse_args()

    try:
        manifest = load_manifest(args.manifest)
        run_preflight(require_clean=not args.allow_dirty)
        files = select_release_files(git_tracked_files(), manifest)
        evidence_files: list[tuple[Path, str]] = []
        if args.evidence:
            evidence_path = evidence_json_path(args.evidence)
            run_evidence_validation(evidence_path)
            evidence_files = collect_platform_evidence_files(evidence_path)
        if args.dry_run:
            print(f"Release package dry run: {len(files)} files selected.")
            for path in files:
                print(path)
            if evidence_files:
                print(f"Platform evidence: {len(evidence_files)} files selected.")
                for _, relative_path in evidence_files:
                    print(f"platform_evidence/{relative_path}")
            return 0

        output_path = args.output or default_output_path(manifest)
        build_release_zip(manifest, files, output_path, evidence_files)
    except RuntimeError as exc:
        print(f"release package failed: {exc}", file=sys.stderr)
        return 1

    print(f"Release package written: {output_path}")
    print(f"Included files: {len(files)}")
    if evidence_files:
        print(f"Included platform evidence files: {len(evidence_files)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
