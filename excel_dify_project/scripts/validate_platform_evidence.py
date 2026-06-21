#!/usr/bin/env python3
"""Validate platform configuration evidence before handoff or packaging."""

from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import re
import struct
import subprocess
import sys
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlparse


REQUIRED_CONFIGURATION_IDS = {
    "agent_home",
    "recommended_questions",
    "knowledge_base",
    "employment_plugin",
    "notice_plugin",
    "consult_plugin",
    "workflow_overview",
    "team_permissions",
    "question_logs_statistics",
}

REQUIRED_ACCEPTANCE_CASE_IDS = {
    "product_scope_and_platform_entry",
    "knowledge_base_quality_review",
    "employment_analysis_happy_path",
    "employment_quality_review",
    "notice_generation_review",
    "consult_hit_with_citations",
    "consult_miss_handoff",
    "sensitive_input_redaction",
    "team_permission_boundary",
    "question_logs_statistics_review",
    "remote_plugin_chain_and_final_gate",
}

REQUIRED_SECURITY_CONFIRMATIONS = {
    "team_only_permissions",
    "api_token_stored_as_secret",
    "screenshots_redacted",
    "sample_data_only",
    "no_sensitive_logs",
    "knowledge_base_desensitized",
}

VALID_STATUSES = {"passed", "pending", "blocked", "not_applicable"}
REMOTE_SMOKE_ACCEPTANCE_CASE_ID = "remote_plugin_chain_and_final_gate"

SENSITIVE_PATTERNS = {
    "bearer_token": re.compile(r"Bearer\s+[A-Za-z0-9._~+/=-]{12,}", re.IGNORECASE),
    "x_api_token_header": re.compile(r"X-API-Token\s*:\s*[A-Za-z0-9._~+/=$\-\{\}<>]{8,}", re.IGNORECASE),
    "api_token_assignment": re.compile(r"ZHIFUTONG_API_TOKEN\s*=\s*[^\s{}$]+"),
    "identity_context_secret_assignment": re.compile(r"ZHIFUTONG_IDENTITY_CONTEXT_SECRET\s*=\s*[^\s{}$]+"),
    "identity_signature_header": re.compile(
        r"X-Zhifutong-Identity-Signature\s*:\s*sha256=[a-f0-9]{32,}",
        re.IGNORECASE,
    ),
    "api_key_assignment": re.compile(
        r"(?:ZHIFUTONG_LLM_API_KEY|ZHIFUTONG_EMBED_API_KEY|DIFY_API_KEY)\s*=\s*[^\s{}$]+"
    ),
    "private_key": re.compile(r"-----BEGIN (?:RSA |OPENSSH |EC |DSA |ENCRYPTED )?PRIVATE KEY-----"),
    "aws_access_key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "github_token": re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{36,}\b"),
    "openai_style_api_key": re.compile(r"\bsk-[A-Za-z0-9]{32,}\b"),
    "jwt_token": re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b"),
    "phone_number": re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"),
    "id_card": re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)"),
    "email": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
}

TEXT_EVIDENCE_SUFFIXES = {
    ".json",
    ".md",
    ".txt",
    ".csv",
    ".yaml",
    ".yml",
    ".log",
}
SCREENSHOT_EVIDENCE_SUFFIXES = {".jpeg", ".jpg", ".png", ".webp"}
ALLOWED_EVIDENCE_SUFFIXES = TEXT_EVIDENCE_SUFFIXES | SCREENSHOT_EVIDENCE_SUFFIXES
MIN_SCREENSHOT_BYTES = 1024
MIN_SCREENSHOT_WIDTH = 640
MIN_SCREENSHOT_HEIGHT = 360
SCREENSHOT_PLACEHOLDER_MARKERS = (
    b"placeholder",
    b"redacted screenshot",
    b"todo",
)
PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
ARCHIVED_REMOTE_SMOKE = "reports/remote_smoke.json"
REQUIRED_PLATFORM_HOST = "chat.dlut.edu.cn"
FUTURE_TIMESTAMP_SKEW = timedelta(minutes=5)
PLACEHOLDER_MARKERS = ("todo", "pending", "replace", "placeholder", "example")
LOCAL_ONLY_HOSTS = {"localhost", "0.0.0.0", "::", "::1"}

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def load_evidence(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError("evidence root must be a JSON object")
    return data


def flatten_strings(value: Any, prefix: str = "$") -> Iterable[tuple[str, str]]:
    if isinstance(value, str):
        yield prefix, value
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from flatten_strings(item, f"{prefix}[{index}]")
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from flatten_strings(item, f"{prefix}.{key}")


def resolve_inside_base(base_dir: Path, relative_path: str) -> Path:
    candidate = Path(relative_path)
    if candidate.is_absolute():
        raise RuntimeError(f"evidence path must be relative: {relative_path}")

    resolved_base = base_dir.resolve()
    resolved_candidate = (base_dir / candidate).resolve()
    if not resolved_candidate.is_relative_to(resolved_base):
        raise RuntimeError(f"evidence path escapes evidence directory: {relative_path}")
    return resolved_candidate


def git_head_commit() -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=REPO_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return result.stdout.strip() if result.returncode == 0 else ""


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_no_sensitive_strings(data: dict[str, Any], errors: list[str]) -> None:
    for path, text in flatten_strings(data):
        for name, pattern in SENSITIVE_PATTERNS.items():
            if pattern.search(text):
                errors.append(f"{path} contains sensitive-looking value: {name}")


def sensitive_pattern_names(text: str) -> list[str]:
    return [
        name
        for name, pattern in SENSITIVE_PATTERNS.items()
        if pattern.search(text)
    ]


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


def validate_platform_url(platform_url: Any, allow_pending: bool, errors: list[str]) -> None:
    text = str(platform_url or "").strip()
    parsed = urlparse(text)
    if parsed.scheme != "https" or parsed.netloc != REQUIRED_PLATFORM_HOST:
        errors.append(f"agent.platform_url must point to https://{REQUIRED_PLATFORM_HOST}")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        errors.append("agent.platform_url must not contain credentials, query strings, or fragments")
    if not allow_pending and is_placeholder_text(text):
        errors.append("agent.platform_url must be a real platform URL, not a placeholder")


def normalize_base_url(value: str) -> str:
    parsed = urlparse(value.strip())
    path = parsed.path.rstrip("/")
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}{path}"


def is_local_only_host(host: str) -> bool:
    normalized = host.strip().lower()
    if normalized in LOCAL_ONLY_HOSTS:
        return True
    try:
        address = ipaddress.ip_address(normalized)
    except ValueError:
        return False
    return address.is_loopback or address.is_unspecified or address.is_link_local


def validate_backend_base_url(backend_base_url: Any, allow_pending: bool, errors: list[str]) -> None:
    text = str(backend_base_url or "").strip()
    if allow_pending and not text:
        return
    if not text:
        errors.append("agent.backend_base_url is required for final evidence")
        return
    parsed = urlparse(text)
    if parsed.scheme != "https" or not parsed.netloc:
        errors.append("agent.backend_base_url must be an absolute HTTPS URL")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        errors.append("agent.backend_base_url must not contain credentials, query strings, or fragments")
    if is_local_only_host(parsed.hostname or ""):
        errors.append("agent.backend_base_url must not point to localhost or loopback addresses")
    host = (parsed.hostname or "").lower()
    if (
        not allow_pending
        and (
            is_placeholder_text(text)
            or "<" in text
            or ">" in text
            or any(ord(char) > 127 for char in host)
        )
    ):
        errors.append("agent.backend_base_url must be a real backend URL, not a placeholder")


def validate_configured_at(value: Any, allow_pending: bool, errors: list[str]) -> None:
    text = str(value or "").strip()
    if allow_pending and not text:
        return
    if not text:
        errors.append("agent.configured_at is required for final evidence")
        return
    try:
        configured_at = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        errors.append("agent.configured_at must be an ISO-8601 timestamp")
        return
    if configured_at.tzinfo is None or configured_at.utcoffset() is None:
        errors.append("agent.configured_at must include a timezone offset")
        return
    if not allow_pending and configured_at > datetime.now(timezone.utc) + FUTURE_TIMESTAMP_SKEW:
        errors.append("agent.configured_at must not be in the future")


def should_scan_evidence_text(path: Path) -> bool:
    return path.suffix.lower() in TEXT_EVIDENCE_SUFFIXES


def is_screenshot_evidence(relative_path: str, resolved: Path) -> bool:
    return relative_path.startswith("screenshots/") or resolved.suffix.lower() in SCREENSHOT_EVIDENCE_SUFFIXES


def validate_supported_evidence_file_type(
    relative_path: str,
    resolved: Path,
    errors: list[str],
    require_final_file: bool,
) -> None:
    if not require_final_file:
        return
    if resolved.suffix.lower() in ALLOWED_EVIDENCE_SUFFIXES:
        return
    errors.append(
        f"evidence file {relative_path} uses unsupported file type; "
        "use PNG/JPEG/WebP screenshots or text/JSON/YAML/CSV/Markdown evidence"
    )


def has_supported_image_header(content: bytes) -> bool:
    return (
        content.startswith(b"\x89PNG\r\n\x1a\n")
        or content.startswith(b"\xff\xd8\xff")
        or (len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP")
    )


def png_has_image_payload(content: bytes) -> bool:
    if not content.startswith(b"\x89PNG\r\n\x1a\n"):
        return False
    offset = 8
    saw_ihdr = False
    saw_iend = False
    idat_chunks: list[bytes] = []
    while offset + 12 <= len(content):
        chunk_length = struct.unpack(">I", content[offset : offset + 4])[0]
        chunk_type = content[offset + 4 : offset + 8]
        data_start = offset + 8
        data_end = data_start + chunk_length
        if data_end + 4 > len(content):
            return False
        data = content[data_start:data_end]
        expected_crc = struct.unpack(">I", content[data_end : data_end + 4])[0]
        actual_crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
        if expected_crc != actual_crc:
            return False
        if not saw_ihdr:
            if chunk_type != b"IHDR" or chunk_length != 13:
                return False
            saw_ihdr = True
        if chunk_type == b"IDAT":
            idat_chunks.append(data)
        elif chunk_type == b"IEND":
            saw_iend = True
            break
        offset = data_end + 4
    if not (saw_ihdr and saw_iend and idat_chunks):
        return False
    try:
        raw_pixels = zlib.decompress(b"".join(idat_chunks))
    except zlib.error:
        return False
    return bool(raw_pixels)


def jpeg_has_image_payload(content: bytes) -> bool:
    if len(content) < 4 or not content.startswith(b"\xff\xd8"):
        return False
    offset = 2
    while offset + 4 <= len(content):
        if content[offset] != 0xFF:
            offset += 1
            continue
        while offset < len(content) and content[offset] == 0xFF:
            offset += 1
        if offset >= len(content):
            return False
        marker = content[offset]
        offset += 1
        if marker in {0xD8, 0xD9}:
            continue
        if offset + 2 > len(content):
            return False
        segment_length = struct.unpack(">H", content[offset : offset + 2])[0]
        if segment_length < 2 or offset + segment_length > len(content):
            return False
        if marker == 0xDA:
            image_start = offset + segment_length
            return len(content) - image_start > 2 and content.rfind(b"\xff\xd9") > image_start
        offset += segment_length
    return False


def webp_has_image_payload(content: bytes) -> bool:
    if len(content) < 20 or content[:4] != b"RIFF" or content[8:12] != b"WEBP":
        return False
    offset = 12
    while offset + 8 <= len(content):
        chunk_type = content[offset : offset + 4]
        chunk_length = struct.unpack("<I", content[offset + 4 : offset + 8])[0]
        data_start = offset + 8
        data_end = data_start + chunk_length
        if data_end > len(content):
            return False
        if chunk_type in {b"VP8 ", b"VP8L"} and chunk_length > 10:
            return True
        offset = data_end + (chunk_length % 2)
    return False


def has_image_payload(content: bytes) -> bool:
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return png_has_image_payload(content)
    if content.startswith(b"\xff\xd8"):
        return jpeg_has_image_payload(content)
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return webp_has_image_payload(content)
    return False


def parse_png_dimensions(content: bytes) -> tuple[int, int] | None:
    if len(content) < 33 or not content.startswith(b"\x89PNG\r\n\x1a\n") or content[12:16] != b"IHDR":
        return None
    width, height = struct.unpack(">II", content[16:24])
    return width, height


def parse_jpeg_dimensions(content: bytes) -> tuple[int, int] | None:
    if len(content) < 4 or not content.startswith(b"\xff\xd8"):
        return None
    offset = 2
    sof_markers = {
        0xC0,
        0xC1,
        0xC2,
        0xC3,
        0xC5,
        0xC6,
        0xC7,
        0xC9,
        0xCA,
        0xCB,
        0xCD,
        0xCE,
        0xCF,
    }
    while offset + 4 <= len(content):
        if content[offset] != 0xFF:
            offset += 1
            continue
        while offset < len(content) and content[offset] == 0xFF:
            offset += 1
        if offset >= len(content):
            return None
        marker = content[offset]
        offset += 1
        if marker in {0xD8, 0xD9}:
            continue
        if offset + 2 > len(content):
            return None
        segment_length = struct.unpack(">H", content[offset : offset + 2])[0]
        if segment_length < 2 or offset + segment_length > len(content):
            return None
        if marker in sof_markers and segment_length >= 7:
            height, width = struct.unpack(">HH", content[offset + 3 : offset + 7])
            return width, height
        offset += segment_length
    return None


def parse_webp_dimensions(content: bytes) -> tuple[int, int] | None:
    if len(content) < 30 or content[:4] != b"RIFF" or content[8:12] != b"WEBP":
        return None
    chunk = content[12:16]
    data = content[20:]
    if chunk == b"VP8X" and len(data) >= 10:
        width = 1 + int.from_bytes(data[4:7], "little")
        height = 1 + int.from_bytes(data[7:10], "little")
        return width, height
    if chunk == b"VP8 " and len(data) >= 10 and data[3:6] == b"\x9d\x01\x2a":
        width = struct.unpack("<H", data[6:8])[0] & 0x3FFF
        height = struct.unpack("<H", data[8:10])[0] & 0x3FFF
        return width, height
    if chunk == b"VP8L" and len(data) >= 5 and data[0] == 0x2F:
        b1, b2, b3, b4 = data[1:5]
        width = 1 + (((b2 & 0x3F) << 8) | b1)
        height = 1 + (((b4 & 0x0F) << 10) | (b3 << 2) | ((b2 & 0xC0) >> 6))
        return width, height
    return None


def parse_image_dimensions(content: bytes) -> tuple[int, int] | None:
    return (
        parse_png_dimensions(content)
        or parse_jpeg_dimensions(content)
        or parse_webp_dimensions(content)
    )


def printable_ascii_strings(content: bytes, min_length: int = 8) -> list[str]:
    matches = re.findall(rb"[\x20-\x7e]{%d,}" % min_length, content)
    return [match.decode("ascii", errors="ignore") for match in matches]


def png_metadata_texts(content: bytes) -> list[str]:
    if not content.startswith(b"\x89PNG\r\n\x1a\n"):
        return []
    texts: list[str] = []
    offset = 8
    while offset + 12 <= len(content):
        chunk_length = struct.unpack(">I", content[offset : offset + 4])[0]
        chunk_type = content[offset + 4 : offset + 8]
        data_start = offset + 8
        data_end = data_start + chunk_length
        if data_end + 4 > len(content):
            break
        data = content[data_start:data_end]
        if chunk_type == b"tEXt":
            texts.extend(printable_ascii_strings(data))
        elif chunk_type == b"iTXt":
            texts.extend(printable_ascii_strings(data))
            try:
                keyword_end = data.index(b"\x00")
                compression_flag = data[keyword_end + 1]
                compression_method = data[keyword_end + 2]
                language_end = data.index(b"\x00", keyword_end + 3)
                translated_keyword_end = data.index(b"\x00", language_end + 1)
            except (IndexError, ValueError):
                offset = data_end + 4
                continue
            text_data = data[translated_keyword_end + 1 :]
            if compression_flag == 1 and compression_method == 0:
                try:
                    texts.extend(printable_ascii_strings(zlib.decompress(text_data)))
                except zlib.error:
                    pass
            elif compression_flag == 0:
                texts.extend(printable_ascii_strings(text_data))
        elif chunk_type == b"zTXt":
            parts = data.split(b"\x00", 1)
            if len(parts) == 2 and parts[1][:1] == b"\x00":
                try:
                    texts.extend(printable_ascii_strings(zlib.decompress(parts[1][1:])))
                except zlib.error:
                    pass
        elif chunk_type in {b"eXIf", b"iCCP"}:
            texts.extend(printable_ascii_strings(data))
        offset = data_end + 4
    return texts


def jpeg_metadata_texts(content: bytes) -> list[str]:
    if len(content) < 4 or not content.startswith(b"\xff\xd8"):
        return []
    texts: list[str] = []
    offset = 2
    while offset + 4 <= len(content):
        if content[offset] != 0xFF:
            offset += 1
            continue
        while offset < len(content) and content[offset] == 0xFF:
            offset += 1
        if offset >= len(content):
            break
        marker = content[offset]
        offset += 1
        if marker in {0xD8, 0xD9}:
            continue
        if marker == 0xDA:
            break
        if offset + 2 > len(content):
            break
        segment_length = struct.unpack(">H", content[offset : offset + 2])[0]
        if segment_length < 2 or offset + segment_length > len(content):
            break
        segment = content[offset + 2 : offset + segment_length]
        if marker == 0xFE or 0xE0 <= marker <= 0xEF:
            texts.extend(printable_ascii_strings(segment))
        offset += segment_length
    return texts


def webp_metadata_texts(content: bytes) -> list[str]:
    if len(content) < 12 or content[:4] != b"RIFF" or content[8:12] != b"WEBP":
        return []
    texts: list[str] = []
    offset = 12
    while offset + 8 <= len(content):
        chunk_type = content[offset : offset + 4]
        chunk_length = struct.unpack("<I", content[offset + 4 : offset + 8])[0]
        data_start = offset + 8
        data_end = data_start + chunk_length
        if data_end > len(content):
            break
        if chunk_type in {b"EXIF", b"XMP ", b"ICCP"}:
            texts.extend(printable_ascii_strings(content[data_start:data_end]))
        offset = data_end + (chunk_length % 2)
    return texts


def image_metadata_texts(content: bytes) -> list[str]:
    return (
        png_metadata_texts(content)
        or jpeg_metadata_texts(content)
        or webp_metadata_texts(content)
    )


def validate_screenshot_evidence_file(relative_path: str, resolved: Path, errors: list[str]) -> None:
    if resolved.suffix.lower() not in SCREENSHOT_EVIDENCE_SUFFIXES:
        errors.append(f"screenshot evidence file {relative_path} must use PNG, JPEG, or WebP format")
        return

    try:
        size = resolved.stat().st_size
        content = resolved.read_bytes()
        head = content[:4096]
    except OSError as exc:
        errors.append(f"screenshot evidence file {relative_path} cannot be read: {exc}")
        return

    if size < MIN_SCREENSHOT_BYTES:
        errors.append(f"screenshot evidence file {relative_path} is too small to prove a real platform screenshot")
    if not has_supported_image_header(head):
        errors.append(f"screenshot evidence file {relative_path} does not look like a PNG, JPEG, or WebP image")
    elif not has_image_payload(content):
        errors.append(f"screenshot evidence file {relative_path} has no image payload")
    dimensions = parse_image_dimensions(head)
    if not dimensions:
        errors.append(f"screenshot evidence file {relative_path} has unreadable image dimensions")
    else:
        width, height = dimensions
        if width < MIN_SCREENSHOT_WIDTH or height < MIN_SCREENSHOT_HEIGHT:
            errors.append(
                f"screenshot evidence file {relative_path} resolution is too small: "
                f"{width}x{height}, expected at least {MIN_SCREENSHOT_WIDTH}x{MIN_SCREENSHOT_HEIGHT}"
            )
    lowered_head = head.lower()
    if any(marker in lowered_head for marker in SCREENSHOT_PLACEHOLDER_MARKERS):
        errors.append(f"screenshot evidence file {relative_path} still looks like a placeholder")
    metadata_sensitive_names = sorted(
        {
            name
            for text in image_metadata_texts(content)
            for name in sensitive_pattern_names(text)
        }
    )
    if metadata_sensitive_names:
        errors.append(
            f"screenshot evidence file {relative_path} metadata contains sensitive-looking value: "
            + ", ".join(metadata_sensitive_names)
        )


def validate_archived_remote_smoke_report(
    relative_path: str,
    resolved: Path,
    errors: list[str],
    require_final_file: bool,
) -> None:
    if relative_path != ARCHIVED_REMOTE_SMOKE or not require_final_file or not resolved.is_file():
        return

    try:
        from scripts.build_release_package import validate_remote_smoke_report

        validate_remote_smoke_report(resolved)
    except Exception as exc:
        errors.append(
            f"evidence file {relative_path} is not a valid ready remote smoke report: {exc}"
        )


def validate_evidence_file_content(
    relative_path: str,
    resolved: Path,
    errors: list[str],
    require_final_file: bool,
) -> None:
    if not resolved.is_file():
        return

    validate_supported_evidence_file_type(relative_path, resolved, errors, require_final_file)
    validate_archived_remote_smoke_report(relative_path, resolved, errors, require_final_file)

    if is_screenshot_evidence(relative_path, resolved) and require_final_file:
        validate_screenshot_evidence_file(relative_path, resolved, errors)

    if not should_scan_evidence_text(resolved):
        return
    try:
        content = resolved.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return
    for name in sensitive_pattern_names(content):
        errors.append(f"evidence file {relative_path} contains sensitive-looking value: {name}")


def validate_remote_smoke_case_notes(
    item: dict[str, Any],
    base_dir: Path,
    normalized_evidence_files: list[str],
    errors: list[str],
) -> None:
    if item.get("id") != REMOTE_SMOKE_ACCEPTANCE_CASE_ID or item.get("status") != "passed":
        return
    if ARCHIVED_REMOTE_SMOKE not in normalized_evidence_files:
        return

    try:
        resolved = resolve_inside_base(base_dir, ARCHIVED_REMOTE_SMOKE)
    except RuntimeError as exc:
        errors.append(str(exc))
        return
    if not resolved.is_file():
        return

    try:
        report = json.loads(resolved.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return
    if not isinstance(report, dict):
        return

    generated_at = report.get("generated_at")
    if not isinstance(generated_at, str) or not generated_at.strip():
        return
    try:
        report_sha256 = file_sha256(resolved)
    except OSError as exc:
        errors.append(f"evidence file {ARCHIVED_REMOTE_SMOKE} cannot be hashed: {exc}")
        return

    notes = str(item.get("notes", ""))
    if f"generated_at={generated_at.strip()}" not in notes:
        errors.append(
            f"acceptance_cases.{REMOTE_SMOKE_ACCEPTANCE_CASE_ID}.notes must include "
            f"{ARCHIVED_REMOTE_SMOKE} generated_at"
        )
    if f"sha256={report_sha256}" not in notes:
        errors.append(
            f"acceptance_cases.{REMOTE_SMOKE_ACCEPTANCE_CASE_ID}.notes must include "
            f"{ARCHIVED_REMOTE_SMOKE} sha256"
        )


def validate_remote_smoke_backend_alignment(
    data: dict[str, Any],
    base_dir: Path,
    allow_pending: bool,
    errors: list[str],
) -> None:
    if allow_pending:
        return
    agent = data.get("agent")
    if not isinstance(agent, dict):
        return
    backend_base_url = str(agent.get("backend_base_url", "")).strip()
    if not backend_base_url:
        return
    try:
        remote_smoke_path = resolve_inside_base(base_dir, ARCHIVED_REMOTE_SMOKE)
    except RuntimeError as exc:
        errors.append(str(exc))
        return
    if not remote_smoke_path.is_file():
        return
    try:
        report = json.loads(remote_smoke_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return
    if not isinstance(report, dict):
        return
    remote_base_url = str(report.get("base_url", "")).strip()
    if remote_base_url and normalize_base_url(backend_base_url) != normalize_base_url(remote_base_url):
        errors.append(f"agent.backend_base_url must match {ARCHIVED_REMOTE_SMOKE} base_url")


def item_map(items: Any, field_name: str, errors: list[str]) -> dict[str, dict[str, Any]]:
    if not isinstance(items, list):
        errors.append(f"{field_name} must be a list")
        return {}

    result: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            errors.append(f"{field_name}[{index}] must be an object")
            continue
        item_id = item.get("id")
        if not isinstance(item_id, str) or not item_id.strip():
            errors.append(f"{field_name}[{index}].id is required")
            continue
        if item_id in result:
            errors.append(f"{field_name} contains duplicate id: {item_id}")
            continue
        result[item_id] = item
    return result


def validate_evidence_files(
    item: dict[str, Any],
    field_name: str,
    base_dir: Path,
    allow_pending: bool,
    errors: list[str],
) -> list[str]:
    status = item.get("status")
    evidence_files = item.get("evidence_files", [])
    if not isinstance(evidence_files, list):
        errors.append(f"{field_name}.{item.get('id')}.evidence_files must be a list")
        return []

    if status == "passed" or not allow_pending:
        if not evidence_files:
            errors.append(f"{field_name}.{item.get('id')} must reference at least one evidence file")

    normalized: list[str] = []
    require_final_file = status == "passed" or not allow_pending
    for relative_path in evidence_files:
        if not isinstance(relative_path, str) or not relative_path.strip():
            errors.append(f"{field_name}.{item.get('id')} has an empty evidence path")
            continue
        path_sensitive_names = sensitive_pattern_names(relative_path)
        if path_sensitive_names:
            errors.append(
                f"{field_name}.{item.get('id')}.evidence_files contains sensitive-looking path: "
                + ", ".join(path_sensitive_names)
            )
            continue
        try:
            resolved = resolve_inside_base(base_dir, relative_path)
        except RuntimeError as exc:
            errors.append(str(exc))
            continue

        normalized.append(relative_path)
        if require_final_file and not resolved.is_file():
            errors.append(f"missing evidence file: {relative_path}")
        validate_evidence_file_content(
            relative_path,
            resolved,
            errors,
            require_final_file=require_final_file,
        )

    if (
        field_name == "acceptance_cases"
        and item.get("id") == REMOTE_SMOKE_ACCEPTANCE_CASE_ID
        and require_final_file
    ):
        if ARCHIVED_REMOTE_SMOKE not in normalized:
            errors.append(
                f"{field_name}.{REMOTE_SMOKE_ACCEPTANCE_CASE_ID} must reference {ARCHIVED_REMOTE_SMOKE}"
            )
        else:
            validate_remote_smoke_case_notes(item, base_dir, normalized, errors)
    return normalized


def validate_items(
    data: dict[str, Any],
    field_name: str,
    required_ids: set[str],
    base_dir: Path,
    allow_pending: bool,
    errors: list[str],
) -> list[str]:
    items = item_map(data.get(field_name), field_name, errors)
    missing = sorted(required_ids - set(items))
    if missing:
        errors.append(f"{field_name} missing required ids: {', '.join(missing)}")

    evidence_files: list[str] = []
    for item_id in sorted(required_ids & set(items)):
        item = items[item_id]
        status = item.get("status")
        if status not in VALID_STATUSES:
            errors.append(f"{field_name}.{item_id}.status must be one of {sorted(VALID_STATUSES)}")
            continue
        if not allow_pending and status != "passed":
            errors.append(f"{field_name}.{item_id}.status must be passed")
        evidence_files.extend(
            validate_evidence_files(item, field_name, base_dir, allow_pending, errors)
        )
    return evidence_files


def validate_agent(data: dict[str, Any], allow_pending: bool, errors: list[str]) -> None:
    agent = data.get("agent")
    if not isinstance(agent, dict):
        errors.append("agent must be an object")
        return

    name = agent.get("name", "")
    platform_url = agent.get("platform_url", "")
    if "智服通" not in str(name):
        errors.append("agent.name must identify 智服通")
    validate_platform_url(platform_url, allow_pending, errors)
    validate_backend_base_url(agent.get("backend_base_url"), allow_pending, errors)

    for field in ["platform_app_id", "configured_by", "repo_commit"]:
        if not allow_pending and not str(agent.get(field, "")).strip():
            errors.append(f"agent.{field} is required for final evidence")
    if not allow_pending and is_placeholder_text(str(agent.get("platform_app_id", ""))):
        errors.append("agent.platform_app_id must be a real platform app id, not a placeholder")
    if not allow_pending and is_placeholder_text(str(agent.get("configured_by", ""))):
        errors.append("agent.configured_by must identify a real platform configurator, not a placeholder")
    validate_configured_at(agent.get("configured_at"), allow_pending, errors)
    repo_commit = str(agent.get("repo_commit", "")).strip()
    current_commit = git_head_commit()
    if not allow_pending and repo_commit and current_commit:
        if len(repo_commit) < 7 or not current_commit.startswith(repo_commit):
            errors.append("agent.repo_commit must match the current Git HEAD")


def validate_security_confirmations(
    data: dict[str, Any],
    allow_pending: bool,
    errors: list[str],
) -> None:
    confirmations = data.get("security_confirmations")
    if not isinstance(confirmations, dict):
        errors.append("security_confirmations must be an object")
        return

    missing = sorted(REQUIRED_SECURITY_CONFIRMATIONS - set(confirmations))
    if missing:
        errors.append("security_confirmations missing keys: " + ", ".join(missing))

    for key in sorted(REQUIRED_SECURITY_CONFIRMATIONS & set(confirmations)):
        if not isinstance(confirmations[key], bool):
            errors.append(f"security_confirmations.{key} must be boolean")
        elif not allow_pending and confirmations[key] is not True:
            errors.append(f"security_confirmations.{key} must be true")


def validate_platform_evidence(path: Path, allow_pending: bool = False) -> tuple[dict[str, Any], list[str], list[str]]:
    data = load_evidence(path)
    base_dir = path.parent
    errors: list[str] = []

    if data.get("schema_version") != "1.0":
        errors.append("schema_version must be 1.0")

    validate_agent(data, allow_pending, errors)
    validate_security_confirmations(data, allow_pending, errors)
    validate_no_sensitive_strings(data, errors)
    configuration_files = validate_items(
        data,
        "configuration_evidence",
        REQUIRED_CONFIGURATION_IDS,
        base_dir,
        allow_pending,
        errors,
    )
    acceptance_files = validate_items(
        data,
        "acceptance_cases",
        REQUIRED_ACCEPTANCE_CASE_IDS,
        base_dir,
        allow_pending,
        errors,
    )
    validate_remote_smoke_backend_alignment(data, base_dir, allow_pending, errors)

    return data, sorted(set(configuration_files + acceptance_files)), errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate a Zhifutong platform evidence package.")
    parser.add_argument("evidence", type=Path, help="Path to evidence.json.")
    parser.add_argument(
        "--allow-pending",
        action="store_true",
        help="Validate template shape without requiring passed statuses or files.",
    )
    args = parser.parse_args()

    try:
        data, evidence_files, errors = validate_platform_evidence(args.evidence, args.allow_pending)
    except RuntimeError as exc:
        print(f"platform evidence failed: {exc}", file=sys.stderr)
        return 1

    if errors:
        print("platform evidence failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    print(
        "Platform evidence validated: "
        f"{len(data.get('configuration_evidence', []))} configuration items, "
        f"{len(data.get('acceptance_cases', []))} acceptance cases, "
        f"{len(evidence_files)} evidence files."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
