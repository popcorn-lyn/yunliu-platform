#!/usr/bin/env python3
"""Build a curated Zhifutong release package from tracked safe files."""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import ipaddress
import json
import subprocess
import sys
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable
from urllib.parse import urlparse


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
DEFAULT_MANIFEST = REPO_ROOT / "docs" / "release_manifest.json"
DEFAULT_RELEASE_DIR = REPO_ROOT / "release"
EVIDENCE_VALIDATOR = PROJECT_ROOT / "scripts" / "validate_platform_evidence.py"
REMOTE_SMOKE_SCHEMA = "zhifutong.remote_platform_smoke.v1"
ARCHIVED_REMOTE_SMOKE = "reports/remote_smoke.json"
FUTURE_TIMESTAMP_SKEW = timedelta(minutes=5)
PLACEHOLDER_REMOTE_BASE_URL_MARKERS = ("example", "placeholder", "replace")
LOCAL_ONLY_HOSTS = {"localhost", "0.0.0.0", "::", "::1"}
REQUIRED_REMOTE_SMOKE_CHECK_IDS = {
    "healthz",
    "readyz",
    "frontend_app",
    "frontend_assets",
    "api_status",
    "demo_status",
    "audit_events_requires_auditor",
    "audit_summary_requires_auditor",
    "employment_analyze",
    "notice_generate",
    "notice_sensitive_redaction",
    "consult_ask",
    "consult_sensitive_redaction",
    "protected_endpoints_require_token",
    "operational_surfaces_require_token",
    "download_endpoint_requires_token",
    "download_endpoint_allows_token",
}
PROTECTED_REMOTE_ENDPOINT_IDS = {
    "employment_analyze",
    "notice_generate",
    "consult_ask",
}
OPERATIONAL_SURFACE_IDS = {
    "files",
    "docs",
    "redoc",
    "openapi_json",
}


def is_placeholder_remote_base_url(base_url: str) -> bool:
    text = base_url.strip()
    parsed_url = urlparse(text)
    host = (parsed_url.hostname or "").lower()
    placeholder_scope = f"{host}{parsed_url.path}".lower()
    return (
        "<" in text
        or ">" in text
        or any(ord(char) > 127 for char in host)
        or host.startswith("your-")
        or any(
            marker in placeholder_scope for marker in PLACEHOLDER_REMOTE_BASE_URL_MARKERS
        )
    )


def is_local_only_host(host: str) -> bool:
    normalized = host.strip().lower()
    if normalized in LOCAL_ONLY_HOSTS:
        return True
    try:
        address = ipaddress.ip_address(normalized)
    except ValueError:
        return False
    return address.is_loopback or address.is_unspecified or address.is_link_local


def validate_remote_smoke_base_url(base_url: str, *, require_https: bool) -> None:
    parsed_url = urlparse(base_url)
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
        raise RuntimeError("remote smoke report base_url must be an absolute http(s) URL")
    if parsed_url.username or parsed_url.password or parsed_url.query or parsed_url.fragment:
        raise RuntimeError(
            "remote smoke report base_url must not contain credentials, query strings, fragments, or tokens"
        )
    if require_https and parsed_url.scheme != "https":
        raise RuntimeError("remote smoke report base_url must use HTTPS before final packaging")
    if is_local_only_host(parsed_url.hostname or ""):
        raise RuntimeError("remote smoke report base_url must not point to localhost or loopback addresses")
    if is_placeholder_remote_base_url(base_url):
        raise RuntimeError("remote smoke report base_url must be a real backend URL, not a placeholder")


def validate_remote_smoke_generated_at(value: object) -> None:
    if not isinstance(value, str) or not value.strip():
        raise RuntimeError("remote smoke report generated_at must be an ISO timestamp with timezone")
    normalized = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise RuntimeError("remote smoke report generated_at must be an ISO timestamp with timezone") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise RuntimeError("remote smoke report generated_at must include timezone")
    if parsed > datetime.now(timezone.utc) + FUTURE_TIMESTAMP_SKEW:
        raise RuntimeError("remote smoke report generated_at must not be in the future")


def remote_smoke_api_status_errors(api_status_check: dict) -> list[str]:
    details = api_status_check.get("details")
    if not isinstance(details, dict):
        return ["remote smoke api_status check must include details"]

    errors: list[str] = []
    if details.get("api_auth_enabled") is not True:
        errors.append("remote smoke api_status must prove API token auth is enabled")
    if details.get("signed_identity_context_enabled") is not True:
        errors.append("remote smoke api_status must prove signed identity context is enabled")
    if details.get("historical_outputs_exposed") is not False:
        errors.append("remote smoke api_status must prove historical outputs are hidden")
    output_ttl_hours = details.get("output_ttl_hours")
    if (
        not isinstance(output_ttl_hours, int)
        or isinstance(output_ttl_hours, bool)
        or not 1 <= output_ttl_hours <= 168
    ):
        errors.append("remote smoke api_status must prove output TTL is 1..168 hours")
    audit_retention_days = details.get("audit_retention_days")
    if (
        not isinstance(audit_retention_days, int)
        or isinstance(audit_retention_days, bool)
        or not 1 <= audit_retention_days <= 365
    ):
        errors.append("remote smoke api_status must prove audit retention is 1..365 days")
    if details.get("raw_detail_export_enabled") is not False:
        errors.append("remote smoke api_status must prove raw detail export is disabled")
    return errors


def remote_smoke_audit_summary_errors(audit_check: dict) -> list[str]:
    details = audit_check.get("details")
    if not isinstance(details, dict):
        return ["remote smoke audit summary check must include details"]

    errors: list[str] = []
    if details.get("identity_secret_configured") is not True:
        errors.append("remote smoke audit summary must prove identity context secret is configured")
    if details.get("non_auditor_status_code") not in {401, 403}:
        errors.append("remote smoke audit summary must reject non-auditor access")
    if details.get("auditor_status_code") != 200:
        errors.append("remote smoke audit summary must allow signed auditor access")

    window_days = details.get("window_days")
    if not isinstance(window_days, int) or isinstance(window_days, bool) or not 1 <= window_days <= 365:
        errors.append("remote smoke audit summary must prove a valid summary window")
    total_events = details.get("total_events")
    if not isinstance(total_events, int) or isinstance(total_events, bool) or total_events < 0:
        errors.append("remote smoke audit summary must prove aggregate event counts")

    aggregate_fields = details.get("aggregate_fields")
    required_fields = {
        "by_event",
        "by_status_code",
        "by_actor",
        "by_role",
        "top_paths",
        "denied_events",
    }
    if not isinstance(aggregate_fields, list) or not required_fields <= set(aggregate_fields):
        errors.append("remote smoke audit summary must prove aggregate-only audit fields")
    return errors


def remote_smoke_audit_events_errors(audit_check: dict) -> list[str]:
    details = audit_check.get("details")
    if not isinstance(details, dict):
        return ["remote smoke audit events check must include details"]

    errors: list[str] = []
    if details.get("identity_secret_configured") is not True:
        errors.append("remote smoke audit events must prove identity context secret is configured")
    if details.get("non_auditor_status_code") not in {401, 403}:
        errors.append("remote smoke audit events must reject non-auditor access")
    if details.get("auditor_status_code") != 200:
        errors.append("remote smoke audit events must allow signed auditor access")

    limit = details.get("limit")
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 100:
        errors.append("remote smoke audit events must prove a bounded event limit")
    returned_count = details.get("returned_count")
    if (
        not isinstance(returned_count, int)
        or isinstance(returned_count, bool)
        or returned_count < 0
        or (isinstance(limit, int) and not isinstance(limit, bool) and returned_count > limit)
    ):
        errors.append("remote smoke audit events must prove bounded sanitized event counts")
    if details.get("has_events_array") is not True:
        errors.append("remote smoke audit events must prove sanitized events are returned as an array")
    if details.get("sensitive_finding_count") != 0:
        errors.append("remote smoke audit events must prove no sensitive values are returned")
    sensitive_finding_types = details.get("sensitive_finding_types")
    if not isinstance(sensitive_finding_types, list) or sensitive_finding_types:
        errors.append("remote smoke audit events must include an empty sensitive finding type list")
    return errors


def remote_smoke_consult_sensitive_redaction_errors(consult_check: dict) -> list[str]:
    details = consult_check.get("details")
    if not isinstance(details, dict):
        return ["remote smoke consult sensitive redaction check must include details"]

    errors: list[str] = []
    if details.get("status_code") != 200:
        errors.append("remote smoke consult sensitive redaction must return HTTP 200")
    if details.get("contains_sensitive_data") is not True:
        errors.append("remote smoke consult sensitive redaction must detect sensitive input")
    redacted_fields = details.get("redacted_fields")
    if not isinstance(redacted_fields, list) or not {"phone", "student_id"} <= set(redacted_fields):
        errors.append("remote smoke consult sensitive redaction must include phone and student_id redaction fields")
    if details.get("sensitive_finding_count") != 0:
        errors.append("remote smoke consult sensitive redaction must not return sensitive values")
    sensitive_finding_types = details.get("sensitive_finding_types")
    if not isinstance(sensitive_finding_types, list) or sensitive_finding_types:
        errors.append("remote smoke consult sensitive redaction must include an empty sensitive finding type list")
    return errors


def remote_smoke_notice_sensitive_redaction_errors(notice_check: dict) -> list[str]:
    details = notice_check.get("details")
    if not isinstance(details, dict):
        return ["remote smoke notice sensitive redaction check must include details"]

    errors: list[str] = []
    if details.get("status_code") != 200:
        errors.append("remote smoke notice sensitive redaction must return HTTP 200")
    if details.get("contains_sensitive_data") is not True:
        errors.append("remote smoke notice sensitive redaction must detect sensitive input")
    redacted_fields = details.get("redacted_fields")
    if not isinstance(redacted_fields, list) or not {"phone", "student_id"} <= set(redacted_fields):
        errors.append("remote smoke notice sensitive redaction must include phone and student_id redaction fields")
    if details.get("sensitive_finding_count") != 0:
        errors.append("remote smoke notice sensitive redaction must not return sensitive values")
    sensitive_finding_types = details.get("sensitive_finding_types")
    if not isinstance(sensitive_finding_types, list) or sensitive_finding_types:
        errors.append("remote smoke notice sensitive redaction must include an empty sensitive finding type list")
    return errors


def remote_smoke_protected_endpoint_errors(protected_check: dict) -> list[str]:
    details = protected_check.get("details")
    if not isinstance(details, dict):
        return ["remote smoke protected endpoint check must include details"]
    status_codes = details.get("status_codes")
    if not isinstance(status_codes, dict):
        return ["remote smoke protected endpoint check must include status_codes"]

    errors: list[str] = []
    missing = sorted(PROTECTED_REMOTE_ENDPOINT_IDS - set(status_codes))
    if missing:
        errors.append("remote smoke protected endpoint status_codes missing: " + ", ".join(missing))
    invalid = sorted(
        endpoint_id
        for endpoint_id in PROTECTED_REMOTE_ENDPOINT_IDS
        if endpoint_id in status_codes and status_codes.get(endpoint_id) not in {401, 403}
    )
    if invalid:
        errors.append("remote smoke protected endpoints must reject missing token: " + ", ".join(invalid))
    return errors


def remote_smoke_operational_surface_errors(surface_check: dict) -> list[str]:
    details = surface_check.get("details")
    if not isinstance(details, dict):
        return ["remote smoke operational surface check must include details"]
    status_codes = details.get("status_codes")
    if not isinstance(status_codes, dict):
        return ["remote smoke operational surface check must include status_codes"]

    errors: list[str] = []
    missing = sorted(OPERATIONAL_SURFACE_IDS - set(status_codes))
    if missing:
        errors.append("remote smoke operational surface status_codes missing: " + ", ".join(missing))
    invalid = sorted(
        surface_id
        for surface_id in OPERATIONAL_SURFACE_IDS
        if surface_id in status_codes and status_codes.get(surface_id) not in {401, 403}
    )
    if invalid:
        errors.append("remote smoke operational surfaces must reject missing token: " + ", ".join(invalid))
    return errors


def remote_smoke_download_endpoint_errors(download_check: dict) -> list[str]:
    details = download_check.get("details")
    if not isinstance(details, dict):
        return ["remote smoke download endpoint check must include details"]

    errors: list[str] = []
    download_path = details.get("download_path")
    if not safe_remote_smoke_download_path(download_path):
        errors.append("remote smoke download endpoint must include a safe /download/ path")
    if details.get("status_code") not in {401, 403}:
        errors.append("remote smoke download endpoint must reject missing token")
    return errors


def safe_remote_smoke_download_path(download_path: object) -> str:
    if not isinstance(download_path, str) or not download_path.strip():
        return ""
    parsed = urlparse(download_path.strip())
    if parsed.scheme or parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment:
        return ""
    if not parsed.path.startswith("/download/"):
        return ""
    return parsed.path


def remote_smoke_download_access_errors(download_check: dict) -> list[str]:
    details = download_check.get("details")
    if not isinstance(details, dict):
        return ["remote smoke download access check must include details"]

    errors: list[str] = []
    download_path = details.get("download_path")
    if not safe_remote_smoke_download_path(download_path):
        errors.append("remote smoke download access must include a safe /download/ path")
    if details.get("status_code") != 200:
        errors.append("remote smoke download access must return HTTP 200 with token")
    byte_count = details.get("byte_count")
    if (
        not isinstance(byte_count, int)
        or isinstance(byte_count, bool)
        or byte_count <= 0
    ):
        errors.append("remote smoke download access must prove a non-empty generated file")
    if details.get("xlsx_zip_header") is not True:
        errors.append("remote smoke download access must return a valid xlsx zip payload")
    return errors


def remote_smoke_download_consistency_errors(endpoint_check: dict, access_check: dict) -> list[str]:
    endpoint_details = endpoint_check.get("details")
    access_details = access_check.get("details")
    if not isinstance(endpoint_details, dict) or not isinstance(access_details, dict):
        return []
    endpoint_path = safe_remote_smoke_download_path(endpoint_details.get("download_path"))
    access_path = safe_remote_smoke_download_path(access_details.get("download_path"))
    if endpoint_path and access_path and endpoint_path != access_path:
        return ["remote smoke download checks must use the same generated file path"]
    return []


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


def validate_remote_smoke_report(path: Path) -> tuple[Path, str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"remote smoke report is invalid JSON: {exc}") from exc

    if not isinstance(data, dict):
        raise RuntimeError("remote smoke report root must be an object")
    if data.get("schema_version") != REMOTE_SMOKE_SCHEMA:
        raise RuntimeError(f"remote smoke report schema_version must be {REMOTE_SMOKE_SCHEMA}")
    if data.get("overall_status") != "ready":
        raise RuntimeError("remote smoke report must be ready before packaging")
    validate_remote_smoke_generated_at(data.get("generated_at"))

    base_url = str(data.get("base_url", ""))
    validate_remote_smoke_base_url(base_url, require_https=True)

    checks = data.get("checks")
    if not isinstance(checks, list) or not checks:
        raise RuntimeError("remote smoke report must contain checks")
    check_by_id = {str(item.get("id")): item for item in checks if isinstance(item, dict)}
    missing = sorted(REQUIRED_REMOTE_SMOKE_CHECK_IDS - set(check_by_id))
    if missing:
        raise RuntimeError("remote smoke report missing required checks: " + ", ".join(missing))
    failed = [str(item.get("id")) for item in checks if isinstance(item, dict) and item.get("status") == "fail"]
    if failed:
        raise RuntimeError("remote smoke report contains failed checks: " + ", ".join(failed))
    warning = [str(item.get("id")) for item in checks if isinstance(item, dict) and item.get("status") == "warn"]
    if warning:
        raise RuntimeError("remote smoke report contains warning checks: " + ", ".join(warning))
    non_pass_required = sorted(
        check_id
        for check_id in REQUIRED_REMOTE_SMOKE_CHECK_IDS
        if check_by_id.get(check_id, {}).get("status") != "pass"
    )
    if non_pass_required:
        raise RuntimeError("remote smoke required checks must pass: " + ", ".join(non_pass_required))
    api_status_errors = remote_smoke_api_status_errors(check_by_id.get("api_status", {}))
    if api_status_errors:
        raise RuntimeError("; ".join(api_status_errors))
    protected_errors = remote_smoke_protected_endpoint_errors(
        check_by_id.get("protected_endpoints_require_token", {})
    )
    if protected_errors:
        raise RuntimeError("; ".join(protected_errors))
    operational_surface_errors = remote_smoke_operational_surface_errors(
        check_by_id.get("operational_surfaces_require_token", {})
    )
    if operational_surface_errors:
        raise RuntimeError("; ".join(operational_surface_errors))
    download_endpoint_errors = remote_smoke_download_endpoint_errors(
        check_by_id.get("download_endpoint_requires_token", {})
    )
    if download_endpoint_errors:
        raise RuntimeError("; ".join(download_endpoint_errors))
    download_access_errors = remote_smoke_download_access_errors(
        check_by_id.get("download_endpoint_allows_token", {})
    )
    if download_access_errors:
        raise RuntimeError("; ".join(download_access_errors))
    download_consistency_errors = remote_smoke_download_consistency_errors(
        check_by_id.get("download_endpoint_requires_token", {}),
        check_by_id.get("download_endpoint_allows_token", {}),
    )
    if download_consistency_errors:
        raise RuntimeError("; ".join(download_consistency_errors))
    audit_summary_errors = remote_smoke_audit_summary_errors(
        check_by_id.get("audit_summary_requires_auditor", {})
    )
    if audit_summary_errors:
        raise RuntimeError("; ".join(audit_summary_errors))
    audit_events_errors = remote_smoke_audit_events_errors(
        check_by_id.get("audit_events_requires_auditor", {})
    )
    if audit_events_errors:
        raise RuntimeError("; ".join(audit_events_errors))
    consult_sensitive_errors = remote_smoke_consult_sensitive_redaction_errors(
        check_by_id.get("consult_sensitive_redaction", {})
    )
    if consult_sensitive_errors:
        raise RuntimeError("; ".join(consult_sensitive_errors))
    notice_sensitive_errors = remote_smoke_notice_sensitive_redaction_errors(
        check_by_id.get("notice_sensitive_redaction", {})
    )
    if notice_sensitive_errors:
        raise RuntimeError("; ".join(notice_sensitive_errors))

    serialized = json.dumps(data, ensure_ascii=False)
    try:
        from scripts.verify_final_artifacts import scan_text
    except ModuleNotFoundError:
        from verify_final_artifacts import scan_text

    sensitive_findings = scan_text(str(path), serialized)
    if sensitive_findings:
        raise RuntimeError("remote smoke report appears to contain token material")

    return path, "remote_smoke.json"


def archived_remote_smoke_file(evidence_files: list[tuple[Path, str]]) -> tuple[Path, str] | None:
    for source_path, relative_path in evidence_files:
        if relative_path == ARCHIVED_REMOTE_SMOKE:
            return source_path, relative_path
    return None


def validate_remote_smoke_attachment(
    evidence_files: list[tuple[Path, str]],
    remote_smoke_file: tuple[Path, str] | None,
) -> None:
    archived = archived_remote_smoke_file(evidence_files)
    if not archived:
        return
    if remote_smoke_file is None:
        raise RuntimeError(
            f"platform evidence references {ARCHIVED_REMOTE_SMOKE}; pass the same report via --remote-smoke"
        )

    archived_sha = file_sha256(archived[0])
    remote_sha = file_sha256(remote_smoke_file[0])
    if archived_sha != remote_sha:
        raise RuntimeError(
            f"--remote-smoke must match platform evidence {ARCHIVED_REMOTE_SMOKE}"
        )


def build_package_metadata(
    manifest: dict,
    files: list[str],
    package_root: str,
    evidence_files: list[tuple[Path, str]] | None = None,
    remote_smoke_file: tuple[Path, str] | None = None,
) -> dict:
    evidence_files = evidence_files or []
    return {
        "schema_version": "zhifutong.release_contents.v1",
        "package_name": manifest["package_name"],
        "version": manifest["version"],
        "git_commit": git_short_sha(),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "package_root": package_root,
        "file_count": len(files),
        "platform_evidence_included": bool(evidence_files),
        "platform_evidence_files": [relative_path for _, relative_path in evidence_files],
        "platform_evidence_file_hashes": [
            {
                "path": relative_path,
                "sha256": file_sha256(source_path),
            }
            for source_path, relative_path in evidence_files
        ],
        "remote_smoke_included": remote_smoke_file is not None,
        "remote_smoke_file": remote_smoke_file[1] if remote_smoke_file else "",
        "remote_smoke_sha256": file_sha256(remote_smoke_file[0]) if remote_smoke_file else "",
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
    remote_smoke_file: tuple[Path, str] | None = None,
) -> Path:
    package_root = f"{manifest['package_name']}/"
    evidence_files = evidence_files or []
    validate_remote_smoke_attachment(evidence_files, remote_smoke_file)
    metadata = build_package_metadata(
        manifest,
        files,
        package_root.rstrip("/"),
        evidence_files,
        remote_smoke_file,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(REPO_ROOT / path, package_root + path)
        for source_path, relative_path in evidence_files:
            archive.write(source_path, package_root + "platform_evidence/" + relative_path)
        if remote_smoke_file:
            source_path, relative_path = remote_smoke_file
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
    parser.add_argument(
        "--remote-smoke",
        type=Path,
        default=None,
        help="Optional remote platform smoke JSON report to attach as evidence.",
    )
    args = parser.parse_args()

    try:
        manifest = load_manifest(args.manifest)
        run_preflight(require_clean=not args.allow_dirty)
        files = select_release_files(git_tracked_files(), manifest)
        evidence_files: list[tuple[Path, str]] = []
        remote_smoke_file: tuple[Path, str] | None = None
        if args.evidence:
            evidence_path = evidence_json_path(args.evidence)
            run_evidence_validation(evidence_path)
            evidence_files = collect_platform_evidence_files(evidence_path)
        if args.remote_smoke:
            remote_smoke_file = validate_remote_smoke_report(args.remote_smoke)
        validate_remote_smoke_attachment(evidence_files, remote_smoke_file)
        if args.dry_run:
            print(f"Release package dry run: {len(files)} files selected.")
            for path in files:
                print(path)
            if evidence_files:
                print(f"Platform evidence: {len(evidence_files)} files selected.")
                for _, relative_path in evidence_files:
                    print(f"platform_evidence/{relative_path}")
            if remote_smoke_file:
                print(f"Platform remote smoke: platform_evidence/{remote_smoke_file[1]}")
            return 0

        output_path = args.output or default_output_path(manifest)
        build_release_zip(manifest, files, output_path, evidence_files, remote_smoke_file)
    except RuntimeError as exc:
        print(f"release package failed: {exc}", file=sys.stderr)
        return 1

    print(f"Release package written: {output_path}")
    print(f"Included files: {len(files)}")
    if evidence_files:
        print(f"Included platform evidence files: {len(evidence_files)}")
    if remote_smoke_file:
        print(f"Included remote smoke report: {remote_smoke_file[1]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
