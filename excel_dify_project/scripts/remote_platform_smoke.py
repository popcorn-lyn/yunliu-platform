#!/usr/bin/env python3
"""Smoke test a deployed Zhifutong backend from the platform side."""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import secrets
import sys
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from zhifutong.security import (  # noqa: E402
    build_signed_identity_headers,
    detect_sensitive_text,
    redact_sensitive_text,
)

DEFAULT_SAMPLE_EXCEL = PROJECT_ROOT / "sample_data" / "employment_sample_anonymized.xlsx"
IGNORED_FRONTEND_REFS = ("data:", "mailto:", "tel:", "#")
SENSITIVE_FRONTEND_MARKERS = ("api_token=", "Authorization: Bearer", "Bearer ")
PLACEHOLDER_BASE_URL_MARKERS = ("example", "placeholder", "replace")
DEFAULT_TOKEN_ENV = "ZHIFUTONG_API_TOKEN"
DEFAULT_IDENTITY_SECRET_ENV = "ZHIFUTONG_IDENTITY_CONTEXT_SECRET"
API_TOKEN_QUERY_NAME = "api_" + "token"
TOKEN_ENV_NAMES = (
    "ZHIFUTONG_" + "API_TOKEN",
    "ZHIFUTONG_" + "IDENTITY_CONTEXT_SECRET",
    "ZHIFUTONG_" + "LLM_API_KEY",
    "ZHIFUTONG_" + "EMBED_API_KEY",
    "DIFY_" + "API_KEY",
)
TOKEN_ENV_PATTERN = "|".join(re.escape(name) for name in TOKEN_ENV_NAMES)
REPORT_REDACTION_PATTERNS = (
    (
        re.compile(r"(Authorization\s*:\s*Bearer\s+)[A-Za-z0-9._~+/=$-]{8,}", re.IGNORECASE),
        r"\1<token>",
    ),
    (
        re.compile(r"(?<![A-Za-z0-9_])(Bearer\s+)[A-Za-z0-9._~+/=$-]{12,}", re.IGNORECASE),
        r"\1<token>",
    ),
    (
        re.compile(rf"(?<![A-Za-z0-9_])({API_TOKEN_QUERY_NAME}=)[^\s\"'<>`&]+", re.IGNORECASE),
        r"\1<token>",
    ),
    (
        re.compile(r"([\"']?X-API-Token[\"']?\s*:\s*[\"']?)[A-Za-z0-9._~+/=$\-\{\}<>]{8,}", re.IGNORECASE),
        r"\1<token>",
    ),
    (
        re.compile(r"(X-Zhifutong-Identity-Signature\s*:\s*)sha256=[a-f0-9]{32,}", re.IGNORECASE),
        r"\1<signature>",
    ),
    (
        re.compile(rf"\b(?P<key>{TOKEN_ENV_PATTERN})\s*=\s*[^\s\"'`]+"),
        r"\g<key>=<token>",
    ),
    (
        re.compile(r"-----BEGIN (?:RSA |OPENSSH |EC |DSA |ENCRYPTED )?PRIVATE KEY-----"),
        "[REDACTED_PRIVATE_KEY]",
    ),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_AWS_ACCESS_KEY]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{36,}\b"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\bsk-[A-Za-z0-9]{32,}\b"), "[REDACTED_API_KEY]"),
    (
        re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b"),
        "[REDACTED_JWT]",
    ),
)
AUDIT_SUMMARY_COUNTER_FIELDS = (
    "by_event",
    "by_status_code",
    "by_actor",
    "by_role",
    "top_paths",
    "denied_events",
)
AUDIT_SUMMARY_ALLOWED_FIELDS = {
    "status",
    "window_days",
    "total_events",
    "earliest_timestamp",
    "latest_timestamp",
    *AUDIT_SUMMARY_COUNTER_FIELDS,
}
AUDIT_EVENT_ALLOWED_FIELDS = {
    "timestamp",
    "event",
    "request_id",
    "status_code",
    "actor",
    "role",
    "method",
    "path",
    "metadata",
}
OPERATIONAL_SURFACE_PATHS = {
    "files": "/files",
    "docs": "/docs",
    "redoc": "/redoc",
    "openapi_json": "/openapi.json",
}
SENSITIVE_INPUT_EXPECTED_TYPES = {"phone", "student_id"}


class FrontendReferenceParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.references: list[str] = []
        self.has_app_root = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._collect(tag, attrs)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._collect(tag, attrs)

    def _collect(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {key.lower(): value for key, value in attrs if value is not None}
        if tag.lower() == "div" and attr_map.get("id") == "app":
            self.has_app_root = True
        for attribute in ("href", "src"):
            value = attr_map.get(attribute)
            if value:
                self.references.append(value.strip())


def normalize_base_url(base_url: str) -> str:
    cleaned = base_url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("base URL must be an absolute http(s) URL")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("base URL must not contain credentials, query strings, fragments, or tokens")
    host = (parsed.hostname or "").lower()
    placeholder_scope = f"{host}{parsed.path}".lower()
    if (
        "<" in cleaned
        or ">" in cleaned
        or any(ord(char) > 127 for char in host)
        or host.startswith("your-")
        or any(marker in placeholder_scope for marker in PLACEHOLDER_BASE_URL_MARKERS)
    ):
        raise ValueError("base URL must be a real deployed backend URL, not a placeholder")
    return cleaned.rstrip("/")


def safe_url_warning(base_url: str) -> str:
    parsed = urlparse(base_url)
    if parsed.scheme == "https":
        return ""
    if parsed.hostname in {"127.0.0.1", "localhost", "::1"}:
        return ""
    return "Public platform callbacks should use HTTPS."


def auth_headers(token: str) -> dict[str, str]:
    token = token.strip()
    return {"Authorization": f"Bearer {token}"} if token else {}


def resolve_cli_token(raw_token: str, token_env: str) -> str:
    token = raw_token.strip()
    if token:
        return token
    env_name = token_env.strip()
    if not env_name:
        return ""
    return os.environ.get(env_name, "").strip()


def resolve_identity_context_secret(secret_env: str) -> str:
    env_name = secret_env.strip()
    if not env_name:
        return ""
    return os.environ.get(env_name, "").strip()


def redact_report_text(value: object) -> str:
    text = redact_sensitive_text(str(value or ""))
    for pattern, replacement in REPORT_REDACTION_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def build_remote_smoke_auditor_headers(identity_context_secret: str) -> dict[str, str]:
    secret = identity_context_secret.strip()
    if not secret:
        return {}
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=5)
    payload = {
        "role": "auditor",
        "sub": "remote-platform-smoke",
        "resource_scope": "",
        "college_scope": [],
        "exp": expires_at.isoformat(timespec="seconds").replace("+00:00", "Z"),
    }
    return build_signed_identity_headers(payload, secret)


def read_response_body(response) -> tuple[int, str, bytes]:
    status_code = int(getattr(response, "status", getattr(response, "code", 0)) or 0)
    content_type = response.headers.get("content-type", "") if getattr(response, "headers", None) else ""
    body = response.read()
    return status_code, content_type, body


def parse_json_body(body: bytes) -> dict[str, Any]:
    try:
        payload = json.loads(body.decode("utf-8"))
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def send_request(
    url: str,
    *,
    method: str = "GET",
    token: str = "",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout: float = 20,
    opener: Callable[..., Any] = urlopen,
) -> dict[str, Any]:
    request_headers = {**auth_headers(token), **(headers or {})}
    request = Request(url, data=body, headers=request_headers, method=method)
    try:
        with opener(request, timeout=timeout) as response:
            status_code, content_type, raw_body = read_response_body(response)
            return {
                "status_code": status_code,
                "content_type": content_type,
                "body": raw_body,
                "json": parse_json_body(raw_body),
                "transport_error": "",
            }
    except HTTPError as exc:
        raw_body = exc.read()
        return {
            "status_code": int(exc.code),
            "content_type": exc.headers.get("content-type", "") if exc.headers else "",
            "body": raw_body,
            "json": parse_json_body(raw_body),
            "transport_error": "",
        }
    except URLError as exc:
        return {
            "status_code": 0,
            "content_type": "",
            "body": b"",
            "json": {},
            "transport_error": redact_report_text(exc.reason),
        }
    except OSError as exc:
        return {
            "status_code": 0,
            "content_type": "",
            "body": b"",
            "json": {},
            "transport_error": redact_report_text(exc),
        }


def build_multipart_file_body(field_name: str, file_path: Path) -> tuple[bytes, str]:
    boundary = "----zhifutong-" + secrets.token_hex(12)
    content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{field_name}"; filename="{file_path.name}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode("utf-8")
    tail = f"\r\n--{boundary}--\r\n".encode("utf-8")
    return head + file_path.read_bytes() + tail, f"multipart/form-data; boundary={boundary}"


def check_result(
    check_id: str,
    label: str,
    response: dict[str, Any],
    predicate: Callable[[dict[str, Any]], bool],
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload = response.get("json", {})
    passed = response.get("transport_error") == "" and predicate(payload)
    safe_details = {
        "status_code": response.get("status_code"),
        "content_type": response.get("content_type"),
        **(details or {}),
    }
    if response.get("transport_error"):
        safe_details["transport_error"] = redact_report_text(response["transport_error"])
    return {
        "id": check_id,
        "label": label,
        "status": "pass" if passed else "fail",
        "details": safe_details,
    }


def check_http_result(
    check_id: str,
    label: str,
    response: dict[str, Any],
    predicate: Callable[[dict[str, Any]], bool],
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    passed = response.get("transport_error") == "" and predicate(response)
    safe_details = {
        "status_code": response.get("status_code"),
        "content_type": response.get("content_type"),
        **(details or {}),
    }
    if response.get("transport_error"):
        safe_details["transport_error"] = redact_report_text(response["transport_error"])
    return {
        "id": check_id,
        "label": label,
        "status": "pass" if passed else "fail",
        "details": safe_details,
    }


def body_text(response: dict[str, Any]) -> str:
    try:
        return response.get("body", b"").decode("utf-8", errors="replace")
    except Exception:
        return ""


def frontend_ref_urls(html: str, page_url: str, base_url: str) -> tuple[list[str], list[str], bool]:
    parser = FrontendReferenceParser()
    parser.feed(html)
    base = urlparse(base_url)
    urls: list[str] = []
    rejected: list[str] = []
    for reference in parser.references:
        lowered = reference.lower()
        if not reference or lowered.startswith(IGNORED_FRONTEND_REFS):
            continue
        resolved = urljoin(page_url, reference)
        parsed = urlparse(resolved)
        if parsed.scheme != base.scheme or parsed.netloc != base.netloc:
            rejected.append(urlparse(reference).path or reference)
            continue
        if parsed.query or parsed.fragment:
            rejected.append(parsed.path)
            continue
        urls.append(resolved)
    return sorted(dict.fromkeys(urls)), sorted(dict.fromkeys(rejected)), parser.has_app_root


def path_labels(urls: list[str]) -> list[str]:
    return [urlparse(url).path for url in urls]


def int_in_range(value: Any, minimum: int, maximum: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and minimum <= value <= maximum


def counter_items_are_aggregate(items: Any) -> bool:
    return isinstance(items, list) and all(
        isinstance(item, dict)
        and set(item) <= {"key", "count"}
        and isinstance(item.get("key"), str)
        and int_in_range(item.get("count"), 0, 10_000_000)
        for item in items
    )


def audit_summary_is_aggregate(payload: dict[str, Any]) -> bool:
    if set(payload) - AUDIT_SUMMARY_ALLOWED_FIELDS:
        return False
    return (
        payload.get("status") == "success"
        and int_in_range(payload.get("window_days"), 1, 365)
        and int_in_range(payload.get("total_events"), 0, 10_000_000)
        and all(counter_items_are_aggregate(payload.get(field)) for field in AUDIT_SUMMARY_COUNTER_FIELDS)
    )


def audit_events_payload_is_sanitized(payload: dict[str, Any]) -> bool:
    if set(payload) - {"status", "count", "event_filter", "limit", "events"}:
        return False
    events = payload.get("events")
    limit = payload.get("limit")
    count = payload.get("count")
    return (
        payload.get("status") == "success"
        and int_in_range(count, 0, 1000)
        and int_in_range(limit, 1, 100)
        and count <= limit
        and isinstance(events, list)
        and len(events) <= limit
        and all(isinstance(event, dict) and not (set(event) - AUDIT_EVENT_ALLOWED_FIELDS) for event in events)
    )


def audit_events_sensitive_finding_types(payload: dict[str, Any]) -> list[str]:
    events = payload.get("events")
    if not isinstance(events, list):
        return []
    serialized = json.dumps(events, ensure_ascii=False, sort_keys=True)
    return detect_sensitive_text(serialized)


def payload_sensitive_finding_types(payload: dict[str, Any]) -> list[str]:
    serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return detect_sensitive_text(serialized)


def redaction_contains_expected_types(redaction: Any) -> bool:
    redacted_fields = redaction.get("redacted_fields") if isinstance(redaction, dict) else []
    return (
        isinstance(redaction, dict)
        and redaction.get("contains_sensitive_data") is True
        and SENSITIVE_INPUT_EXPECTED_TYPES <= set(redacted_fields if isinstance(redacted_fields, list) else [])
    )


def notice_sensitive_redaction_ok(payload: dict[str, Any], sensitive_types: list[str]) -> bool:
    return (
        payload.get("status") == "success"
        and bool(payload.get("notice_text"))
        and redaction_contains_expected_types(payload.get("notice_redaction"))
        and not sensitive_types
    )


def consult_sensitive_redaction_ok(payload: dict[str, Any], sensitive_types: list[str]) -> bool:
    return (
        payload.get("status") in {"success", "not_found"}
        and payload.get("retrieval_status") in {"hit", "partial", "not_found", "blocked"}
        and redaction_contains_expected_types(payload.get("redaction"))
        and not sensitive_types
    )


def api_status_is_platform_ready(payload: dict[str, Any]) -> bool:
    return (
        payload.get("status") == "ok"
        and payload.get("api_auth_enabled") is True
        and payload.get("signed_identity_context_enabled") is True
        and payload.get("historical_outputs_exposed") is False
        and int_in_range(payload.get("output_ttl_hours"), 1, 168)
        and int_in_range(payload.get("audit_retention_days"), 1, 365)
        and payload.get("raw_detail_export_enabled") is False
    )


def unauthorized_response(response: dict[str, Any]) -> bool:
    return response.get("transport_error") == "" and response.get("status_code") in {401, 403}


def downloaded_xlsx_is_valid(response: dict[str, Any]) -> bool:
    body = response.get("body", b"")
    return (
        response.get("transport_error") == ""
        and response.get("status_code") == 200
        and isinstance(body, bytes)
        and bool(body)
        and body.startswith(b"PK")
    )


def safe_same_origin_download_path(download_url: Any, base_url: str) -> str:
    if not isinstance(download_url, str) or not download_url.strip():
        return ""
    base = urlparse(base_url)
    parsed = urlparse(urljoin(base_url + "/", download_url.strip()))
    if parsed.scheme != base.scheme or parsed.netloc != base.netloc:
        return ""
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        return ""
    if not parsed.path.startswith("/download/"):
        return ""
    return parsed.path


def run_remote_smoke(
    base_url: str,
    *,
    token: str = "",
    identity_context_secret: str = "",
    sample_excel: Path = DEFAULT_SAMPLE_EXCEL,
    timeout: float = 20,
    opener: Callable[..., Any] = urlopen,
) -> dict[str, Any]:
    normalized_base = normalize_base_url(base_url)
    checks: list[dict[str, Any]] = []

    warning = safe_url_warning(normalized_base)
    if warning:
        checks.append({
            "id": "public_https",
            "label": "公开平台回调地址应使用 HTTPS",
            "status": "warn",
            "details": {"message": warning},
        })

    health = send_request(
        f"{normalized_base}/healthz",
        token=token,
        timeout=timeout,
        opener=opener,
    )
    checks.append(
        check_result(
            "healthz",
            "/healthz 存活探针",
            health,
            lambda payload: payload.get("status") == "ok",
            {"version": health.get("json", {}).get("version")},
        )
    )

    readiness = send_request(
        f"{normalized_base}/readyz",
        token=token,
        timeout=timeout,
        opener=opener,
    )
    checks.append(
        check_result(
            "readyz",
            "/readyz 就绪探针",
            readiness,
            lambda payload: payload.get("status") == "ready"
            and all(item.get("status") == "pass" for item in payload.get("checks", [])),
            {"check_count": len(readiness.get("json", {}).get("checks", []))},
        )
    )

    frontend_app = send_request(
        f"{normalized_base}/app/",
        token=token,
        timeout=timeout,
        opener=opener,
    )
    frontend_html = body_text(frontend_app)
    asset_urls, rejected_refs, has_app_root = frontend_ref_urls(
        frontend_html,
        f"{normalized_base}/app/",
        normalized_base,
    )
    checks.append(
        check_http_result(
            "frontend_app",
            "/app/ Vue 工作台入口",
            frontend_app,
            lambda response: response.get("status_code") == 200
            and "html" in str(response.get("content_type", "")).lower()
            and has_app_root
            and not any(marker in frontend_html for marker in SENSITIVE_FRONTEND_MARKERS),
            {
                "has_app_root": has_app_root,
                "asset_reference_count": len(asset_urls),
                "rejected_reference_count": len(rejected_refs),
            },
        )
    )

    asset_results = [
        (url, send_request(url, token=token, timeout=timeout, opener=opener))
        for url in asset_urls
    ]
    failed_asset_paths = [
        urlparse(url).path
        for url, response in asset_results
        if response.get("transport_error")
        or response.get("status_code") != 200
        or not response.get("body")
    ]
    checks.append(
        {
            "id": "frontend_assets",
            "label": "/app/ 引用资源可访问",
            "status": "pass" if asset_urls and not rejected_refs and not failed_asset_paths else "fail",
            "details": {
                "asset_count": len(asset_urls),
                "checked_paths": path_labels(asset_urls),
                "rejected_paths": rejected_refs,
                "failed_paths": failed_asset_paths,
            },
        }
    )

    api_status = send_request(
        f"{normalized_base}/api/status",
        token=token,
        timeout=timeout,
        opener=opener,
    )
    checks.append(
        check_result(
            "api_status",
            "/api/status 服务状态",
            api_status,
            api_status_is_platform_ready,
            {
                "api_auth_enabled": api_status.get("json", {}).get("api_auth_enabled"),
                "signed_identity_context_enabled": api_status.get("json", {}).get("signed_identity_context_enabled"),
                "historical_outputs_exposed": api_status.get("json", {}).get("historical_outputs_exposed"),
                "output_ttl_hours": api_status.get("json", {}).get("output_ttl_hours"),
                "audit_retention_days": api_status.get("json", {}).get("audit_retention_days"),
                "raw_detail_export_enabled": api_status.get("json", {}).get("raw_detail_export_enabled"),
            },
        )
    )

    demo_status = send_request(
        f"{normalized_base}/demo/status",
        token=token,
        timeout=timeout,
        opener=opener,
    )
    checks.append(
        check_result(
            "demo_status",
            "/demo/status 演示能力",
            demo_status,
            lambda payload: payload.get("status") == "ready",
            {"step_count": len(demo_status.get("json", {}).get("steps", []))},
        )
    )

    body, multipart_type = build_multipart_file_body("excel_file", sample_excel)
    employment = send_request(
        f"{normalized_base}/excel/analyze",
        method="POST",
        token=token,
        headers={"Content-Type": multipart_type},
        body=body,
        timeout=timeout,
        opener=opener,
    )
    employment_payload = employment.get("json", {})
    download_path = safe_same_origin_download_path(employment_payload.get("download_url"), normalized_base)
    checks.append(
        check_result(
            "employment_analyze",
            "/excel/analyze 就业数据分析插件",
            employment,
            lambda payload: payload.get("status") == "success" and int(payload.get("total_count", 0)) > 0,
            {
                "total_count": employment_payload.get("total_count"),
                "data_quality_score": employment_payload.get("data_quality_score"),
                "has_download_url": bool(employment_payload.get("download_url")),
                "has_safe_download_path": bool(download_path),
            },
        )
    )

    notice_body = json.dumps(
        {
            "topic": "就业数据核查",
            "audience": "各学部、学院",
            "deadline": "2026年6月20日17:00前",
            "notice_type": "核查通知",
        },
        ensure_ascii=False,
    ).encode("utf-8")
    notice = send_request(
        f"{normalized_base}/notice/generate",
        method="POST",
        token=token,
        headers={"Content-Type": "application/json"},
        body=notice_body,
        timeout=timeout,
        opener=opener,
    )
    notice_payload = notice.get("json", {})
    checks.append(
        check_result(
            "notice_generate",
            "/notice/generate 通知生成插件",
            notice,
            lambda payload: payload.get("status") == "success" and bool(payload.get("notice_text")),
            {
                "notice_type": notice_payload.get("notice_type"),
                "has_llm_prompt": bool(notice_payload.get("llm_prompt")),
            },
        )
    )

    notice_sensitive_body = json.dumps(
        {
            "topic": "学生手机号13800138000、学号202612345678推荐表补办提醒",
            "audience": "各学部、学院",
            "deadline": "2026年6月20日17:00前",
            "notice_type": "核查通知",
        },
        ensure_ascii=False,
    ).encode("utf-8")
    notice_sensitive = send_request(
        f"{normalized_base}/notice/generate",
        method="POST",
        token=token,
        headers={"Content-Type": "application/json"},
        body=notice_sensitive_body,
        timeout=timeout,
        opener=opener,
    )
    notice_sensitive_payload = notice_sensitive.get("json", {})
    notice_sensitive_types = payload_sensitive_finding_types(notice_sensitive_payload)
    notice_sensitive_redaction = notice_sensitive_payload.get("notice_redaction", {})
    checks.append(
        check_result(
            "notice_sensitive_redaction",
            "/notice/generate 通知敏感输入脱敏",
            notice_sensitive,
            lambda payload: notice_sensitive_redaction_ok(payload, notice_sensitive_types),
            {
                "notice_type": notice_sensitive_payload.get("notice_type"),
                "contains_sensitive_data": (
                    notice_sensitive_redaction.get("contains_sensitive_data")
                    if isinstance(notice_sensitive_redaction, dict)
                    else None
                ),
                "redacted_fields": (
                    notice_sensitive_redaction.get("redacted_fields")
                    if isinstance(notice_sensitive_redaction, dict)
                    else []
                ),
                "sensitive_finding_count": len(notice_sensitive_types),
                "sensitive_finding_types": notice_sensitive_types,
            },
        )
    )

    consult_body = json.dumps(
        {"question": "学生网签后还需要纸质三方吗？"},
        ensure_ascii=False,
    ).encode("utf-8")
    consult = send_request(
        f"{normalized_base}/consult/ask",
        method="POST",
        token=token,
        headers={"Content-Type": "application/json"},
        body=consult_body,
        timeout=timeout,
        opener=opener,
    )
    consult_payload = consult.get("json", {})
    checks.append(
        check_result(
            "consult_ask",
            "/consult/ask 咨询问答插件",
            consult,
            lambda payload: payload.get("status") in {"success", "not_found"}
            and payload.get("retrieval_status") in {"hit", "partial", "not_found", "blocked"},
            {
                "retrieval_status": consult_payload.get("retrieval_status"),
                "handoff_required": consult_payload.get("handoff_required"),
                "citation_count": len(consult_payload.get("citations", [])),
            },
        )
    )

    consult_sensitive_body = json.dumps(
        {"question": "我是测试学生，手机号13800138000，学号202612345678，想咨询推荐表补办。"},
        ensure_ascii=False,
    ).encode("utf-8")
    consult_sensitive = send_request(
        f"{normalized_base}/consult/ask",
        method="POST",
        token=token,
        headers={"Content-Type": "application/json"},
        body=consult_sensitive_body,
        timeout=timeout,
        opener=opener,
    )
    consult_sensitive_payload = consult_sensitive.get("json", {})
    consult_sensitive_types = payload_sensitive_finding_types(consult_sensitive_payload)
    checks.append(
        check_result(
            "consult_sensitive_redaction",
            "/consult/ask 咨询敏感输入脱敏",
            consult_sensitive,
            lambda payload: consult_sensitive_redaction_ok(payload, consult_sensitive_types),
            {
                "retrieval_status": consult_sensitive_payload.get("retrieval_status"),
                "handoff_required": consult_sensitive_payload.get("handoff_required"),
                "contains_sensitive_data": (
                    consult_sensitive_payload.get("redaction", {}).get("contains_sensitive_data")
                    if isinstance(consult_sensitive_payload.get("redaction"), dict)
                    else None
                ),
                "redacted_fields": (
                    consult_sensitive_payload.get("redaction", {}).get("redacted_fields")
                    if isinstance(consult_sensitive_payload.get("redaction"), dict)
                    else []
                ),
                "sensitive_finding_count": len(consult_sensitive_types),
                "sensitive_finding_types": consult_sensitive_types,
            },
        )
    )

    unauth_employment = send_request(
        f"{normalized_base}/excel/analyze",
        method="POST",
        token="",
        headers={"Content-Type": multipart_type},
        body=body,
        timeout=timeout,
        opener=opener,
    )
    unauth_notice = send_request(
        f"{normalized_base}/notice/generate",
        method="POST",
        token="",
        headers={"Content-Type": "application/json"},
        body=notice_body,
        timeout=timeout,
        opener=opener,
    )
    unauth_consult = send_request(
        f"{normalized_base}/consult/ask",
        method="POST",
        token="",
        headers={"Content-Type": "application/json"},
        body=consult_body,
        timeout=timeout,
        opener=opener,
    )
    protected_statuses = {
        "employment_analyze": unauth_employment.get("status_code"),
        "notice_generate": unauth_notice.get("status_code"),
        "consult_ask": unauth_consult.get("status_code"),
    }
    checks.append(
        {
            "id": "protected_endpoints_require_token",
            "label": "受保护插件拒绝无 token 请求",
            "status": (
                "pass"
                if all(
                    unauthorized_response(response)
                    for response in (unauth_employment, unauth_notice, unauth_consult)
                )
                else "fail"
            ),
            "details": {"status_codes": protected_statuses},
        }
    )

    operational_surface_responses = {
        surface_id: send_request(
            f"{normalized_base}{path}",
            token="",
            timeout=timeout,
            opener=opener,
        )
        for surface_id, path in OPERATIONAL_SURFACE_PATHS.items()
    }
    checks.append(
        {
            "id": "operational_surfaces_require_token",
            "label": "运维和接口文档入口拒绝无 token 请求",
            "status": (
                "pass"
                if all(unauthorized_response(response) for response in operational_surface_responses.values())
                else "fail"
            ),
            "details": {
                "paths": OPERATIONAL_SURFACE_PATHS,
                "status_codes": {
                    surface_id: response.get("status_code")
                    for surface_id, response in operational_surface_responses.items()
                },
            },
        }
    )

    download_without_token = (
        send_request(
            f"{normalized_base}{download_path}",
            token="",
            timeout=timeout,
            opener=opener,
        )
        if download_path
        else {
            "status_code": 0,
            "content_type": "",
            "body": b"",
            "json": {},
            "transport_error": "missing or unsafe download_url",
        }
    )
    checks.append(
        {
            "id": "download_endpoint_requires_token",
            "label": "生成文件下载入口拒绝无 token 请求",
            "status": "pass" if unauthorized_response(download_without_token) else "fail",
            "details": {
                "download_path": download_path,
                "status_code": download_without_token.get("status_code"),
            },
        }
    )

    download_with_token = (
        send_request(
            f"{normalized_base}{download_path}",
            token=token,
            timeout=timeout,
            opener=opener,
        )
        if download_path
        else {
            "status_code": 0,
            "content_type": "",
            "body": b"",
            "json": {},
            "transport_error": "missing or unsafe download_url",
        }
    )
    download_body = download_with_token.get("body", b"")
    checks.append(
        {
            "id": "download_endpoint_allows_token",
            "label": "生成文件下载入口允许 token 请求",
            "status": "pass" if downloaded_xlsx_is_valid(download_with_token) else "fail",
            "details": {
                "download_path": download_path,
                "status_code": download_with_token.get("status_code"),
                "content_type": download_with_token.get("content_type"),
                "byte_count": len(download_body) if isinstance(download_body, bytes) else 0,
                "xlsx_zip_header": isinstance(download_body, bytes) and download_body.startswith(b"PK"),
            },
        }
    )

    audit_events_without_signed_identity = send_request(
        f"{normalized_base}/audit/events?limit=1",
        token=token,
        timeout=timeout,
        opener=opener,
    )
    audit_events_with_signed_identity = send_request(
        f"{normalized_base}/audit/events?limit=1",
        token=token,
        headers=build_remote_smoke_auditor_headers(identity_context_secret),
        timeout=timeout,
        opener=opener,
    )
    audit_events_payload = audit_events_with_signed_identity.get("json", {})
    audit_events_sensitive_types = audit_events_sensitive_finding_types(audit_events_payload)
    checks.append(
        {
            "id": "audit_events_requires_auditor",
            "label": "/audit/events 审计明细需审计身份",
            "status": (
                "pass"
                if identity_context_secret.strip()
                and unauthorized_response(audit_events_without_signed_identity)
                and audit_events_with_signed_identity.get("transport_error") == ""
                and audit_events_with_signed_identity.get("status_code") == 200
                and audit_events_payload_is_sanitized(audit_events_payload)
                and not audit_events_sensitive_types
                else "fail"
            ),
            "details": {
                "identity_secret_configured": bool(identity_context_secret.strip()),
                "non_auditor_status_code": audit_events_without_signed_identity.get("status_code"),
                "auditor_status_code": audit_events_with_signed_identity.get("status_code"),
                "limit": audit_events_payload.get("limit"),
                "returned_count": audit_events_payload.get("count"),
                "has_events_array": isinstance(audit_events_payload.get("events"), list),
                "sensitive_finding_count": len(audit_events_sensitive_types),
                "sensitive_finding_types": audit_events_sensitive_types,
            },
        }
    )

    audit_without_signed_identity = send_request(
        f"{normalized_base}/audit/summary?window_days=7",
        token=token,
        timeout=timeout,
        opener=opener,
    )
    audit_with_signed_identity = send_request(
        f"{normalized_base}/audit/summary?window_days=7",
        token=token,
        headers=build_remote_smoke_auditor_headers(identity_context_secret),
        timeout=timeout,
        opener=opener,
    )
    audit_payload = audit_with_signed_identity.get("json", {})
    checks.append(
        {
            "id": "audit_summary_requires_auditor",
            "label": "/audit/summary 审计汇总需审计身份",
            "status": (
                "pass"
                if identity_context_secret.strip()
                and unauthorized_response(audit_without_signed_identity)
                and audit_with_signed_identity.get("transport_error") == ""
                and audit_with_signed_identity.get("status_code") == 200
                and audit_summary_is_aggregate(audit_payload)
                else "fail"
            ),
            "details": {
                "identity_secret_configured": bool(identity_context_secret.strip()),
                "non_auditor_status_code": audit_without_signed_identity.get("status_code"),
                "auditor_status_code": audit_with_signed_identity.get("status_code"),
                "window_days": audit_payload.get("window_days"),
                "total_events": audit_payload.get("total_events"),
                "aggregate_fields": [
                    field
                    for field in AUDIT_SUMMARY_COUNTER_FIELDS
                    if field in audit_payload
                ],
            },
        }
    )

    statuses = {item["status"] for item in checks}
    overall = "failed" if "fail" in statuses else "ready_with_warnings" if "warn" in statuses else "ready"
    return {
        "schema_version": "zhifutong.remote_platform_smoke.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "base_url": normalized_base,
        "overall_status": overall,
        "checks": checks,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke test a deployed Zhifutong backend.")
    parser.add_argument("--base-url", required=True, help="Public backend base URL without query string or fragment.")
    parser.add_argument(
        "--token-env",
        default=DEFAULT_TOKEN_ENV,
        help=f"Environment variable containing the API token. Defaults to {DEFAULT_TOKEN_ENV}.",
    )
    parser.add_argument(
        "--identity-secret-env",
        default=DEFAULT_IDENTITY_SECRET_ENV,
        help=(
            "Environment variable containing the signed identity context secret. "
            f"Defaults to {DEFAULT_IDENTITY_SECRET_ENV}."
        ),
    )
    parser.add_argument(
        "--token",
        default="",
        help="API token literal. Prefer --token-env so secrets are not exposed in process arguments.",
    )
    parser.add_argument("--sample-excel", type=Path, default=DEFAULT_SAMPLE_EXCEL)
    parser.add_argument("--timeout", type=float, default=20)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    try:
        report = run_remote_smoke(
            args.base_url,
            token=resolve_cli_token(args.token, args.token_env),
            identity_context_secret=resolve_identity_context_secret(args.identity_secret_env),
            sample_excel=args.sample_excel,
            timeout=args.timeout,
        )
    except Exception as exc:
        print(f"remote smoke failed: {exc}", file=sys.stderr)
        return 1

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Remote smoke report written: {args.output}")

    print(f"Remote platform smoke: {report['overall_status']}")
    for item in report["checks"]:
        print(f"- {item['id']}: {item['status']}")
    return 1 if report["overall_status"] == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
