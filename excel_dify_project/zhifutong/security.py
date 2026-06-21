"""Small security helpers for upload and output-file handling."""

import base64
import binascii
import hmac
import json
import re
import secrets
import mimetypes
import zipfile
from collections import Counter
from hashlib import sha256
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from typing import Any, Iterable, Optional

import pandas as pd
from fastapi import HTTPException, Request, status
from fastapi.responses import JSONResponse

from .config import settings

ALLOWED_UPLOAD_SUFFIXES = {".xlsx", ".xls"}
ALLOWED_CONSULT_UPLOAD_SUFFIXES = {".docx", ".pdf", ".txt", ".md", ".markdown"}
PUBLIC_OUTPUT_SUFFIXES = {".xlsx", ".docx"}

GENERATED_PREFIXES = (
    "毕业去向正式统计_",
    "就业工作简报初稿_",
)
KEEP_OUTPUT_NAMES = {".gitkeep"}

SENSITIVE_FIELD_KEYWORDS = (
    "姓名",
    "学生姓名",
    "学号",
    "身份证",
    "证件号",
    "手机号",
    "手机",
    "联系电话",
    "电话",
    "邮箱",
    "email",
    "QQ",
    "微信",
    "地址",
    "家庭住址",
    "生源地",
    "户籍",
    "档案",
    "单位名称",
    "签约单位",
    "就业单位",
)

PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
ID_CARD_RE = re.compile(r"(?<!\d)\d{6}(?:18|19|20)\d{2}\d{7}[\dXx](?!\d)")
EMAIL_RE = re.compile(
    r"(?i)(?<![A-Z0-9._%+-])[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}(?![A-Z0-9._%+-])"
)
STUDENT_ID_RE = re.compile(r"(?<!\d)(?:20\d{8,12}|SYN\d{3,})(?!\d)")
FORMULA_PREFIXES = ("=", "+", "-", "@")

CONTENT_TYPES = {
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".xls": "application/vnd.ms-excel",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}

VALID_ROLES = {
    "admin",
    "employment_admin",
    "college_operator",
    "consult_admin",
    "auditor",
}
IDENTITY_CONTEXT_HEADER = "x-zhifutong-identity"
IDENTITY_CONTEXT_SIGNATURE_HEADER = "x-zhifutong-identity-signature"
IDENTITY_CONTEXT_MAX_TTL_SECONDS = 24 * 60 * 60
AUDIT_READER_ROLES = {"admin", "auditor"}
EMPLOYMENT_MANAGER_ROLES = {"admin", "employment_admin"}
CONSULT_MANAGER_ROLES = {"admin", "consult_admin"}
SCOPED_FILE_ROLES = {"college_operator"}
SENSITIVE_AUDIT_KEYS = {
    "authorization",
    "cookie",
    "token",
    "api_token",
    "api_key",
    "secret",
    "password",
    "raw_excel_rows",
    "question",
    "prompt",
}
AUDIT_FILENAME_KEYS = {
    "filename",
    "file_name",
    "upload_file_name",
    "original_filename",
}
AUDIT_SCOPE_KEYS = {
    "resource_scope",
    "request_resource_scope",
    "college_scope",
    "request_college_scope",
}
AUDIT_MAX_LIMIT = 200


class PublicError(Exception):
    """Error whose message is safe to return to API clients."""

    def __init__(self, message: str, *, error_code: str = "", status_code: int = 400):
        super().__init__(message)
        self.error_code = error_code
        self.status_code = status_code


class IdentityContextError(Exception):
    """Signed identity context was supplied but cannot be trusted."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def audit_event(
    event: str,
    request: Optional[Request] = None,
    status_code: Optional[int] = None,
    **metadata: Any,
) -> None:
    if not getattr(settings, "audit_log_enabled", False):
        return

    record = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "event": event,
        "request_id": getattr(request.state, "request_id", None) if request else None,
        "status_code": status_code,
        "actor": audit_actor(request, event),
        "role": audit_role(request, event),
        "method": request.method if request else None,
        "path": str(request.url.path) if request else None,
        "metadata": sanitize_audit_metadata(metadata),
    }
    record = {key: value for key, value in record.items() if value is not None}

    try:
        log_path = getattr(settings, "audit_log_file", None)
        if log_path is None:
            return
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as log_file:
            log_file.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
    except OSError:
        return


def audit_actor(request: Optional[Request], event: str) -> str:
    if request is None:
        return "system"
    if event == "auth.failed":
        return "token_invalid_or_missing"
    if not settings.api_auth_enabled:
        return "local_demo"

    token_supplied = any(
        (
            request.headers.get("authorization"),
            request.headers.get("x-api-token"),
            request.query_params.get("api_token"),
        )
    )
    path = request.url.path
    protected_path = path in {
        "/excel/analyze",
        "/excel/daily-dispatch",
        "/brief/review",
        "/brief/polish",
        "/notice/generate",
        "/notice/polish",
        "/consult/ask",
        "/files",
        "/docs",
        "/redoc",
        "/openapi.json",
        "/audit/events",
        "/audit/summary",
    } or path.startswith("/download/")
    if token_supplied and protected_path:
        return "authenticated"
    return "anonymous"


def audit_role(request: Optional[Request], event: Optional[str] = None) -> str:
    if request is None:
        return "system"
    if event == "auth.failed":
        return "unknown"
    return getattr(request.state, "role", None) or resolve_request_role(request)


def normalize_role(role: Any) -> str:
    normalized = str(role or "").strip().lower().replace("-", "_")
    if normalized in VALID_ROLES:
        return normalized
    return "employment_admin"


def normalize_signed_role(role: Any) -> str:
    normalized = str(role or "").strip().lower().replace("-", "_")
    if normalized not in VALID_ROLES:
        raise IdentityContextError("invalid_role")
    return normalized


def normalize_college_scope(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        candidates = value.split(",")
    elif isinstance(value, (list, tuple, set)):
        candidates = value
    else:
        candidates = []

    colleges = []
    for item in candidates:
        college = str(item or "").strip()
        if college and college not in colleges:
            colleges.append(college[:80])
    return tuple(colleges[:20])


def encode_identity_payload(payload: dict[str, Any]) -> str:
    raw_payload = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw_payload).decode("ascii").rstrip("=")


def sign_identity_payload(encoded_payload: str, secret: str) -> str:
    try:
        payload_bytes = encoded_payload.encode("ascii")
    except UnicodeEncodeError:
        raise IdentityContextError("malformed_payload")
    digest = hmac.new(secret.encode("utf-8"), payload_bytes, sha256).hexdigest()
    return f"sha256={digest}"


def _decode_identity_payload(encoded_payload: str) -> dict[str, Any]:
    padding = "=" * (-len(encoded_payload) % 4)
    try:
        raw_payload = base64.urlsafe_b64decode((encoded_payload + padding).encode("ascii"))
        payload = json.loads(raw_payload.decode("utf-8"))
    except (binascii.Error, UnicodeDecodeError, json.JSONDecodeError):
        raise IdentityContextError("malformed_payload")
    if not isinstance(payload, dict):
        raise IdentityContextError("payload_not_object")
    return payload


def _parse_identity_expiration(value: Any, now: datetime) -> datetime:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        expires_at = datetime.fromtimestamp(value, tz=timezone.utc)
    elif isinstance(value, str) and value.strip():
        text = value.strip()
        if text.isdigit():
            expires_at = datetime.fromtimestamp(int(text), tz=timezone.utc)
        else:
            try:
                expires_at = datetime.fromisoformat(text.replace("Z", "+00:00"))
            except ValueError:
                raise IdentityContextError("invalid_expiration")
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            else:
                expires_at = expires_at.astimezone(timezone.utc)
    else:
        raise IdentityContextError("missing_expiration")

    if expires_at <= now:
        raise IdentityContextError("expired")
    if (expires_at - now).total_seconds() > IDENTITY_CONTEXT_MAX_TTL_SECONDS:
        raise IdentityContextError("expiration_too_far")
    return expires_at


def verify_identity_context(
    encoded_payload: str,
    signature: str,
    secret: str,
    *,
    now: Optional[datetime] = None,
) -> dict[str, Any]:
    if not secret:
        raise IdentityContextError("secret_not_configured")
    if not encoded_payload or not signature:
        raise IdentityContextError("missing_signed_identity_header")

    expected = sign_identity_payload(encoded_payload, secret)
    normalized_signature = signature.strip().lower()
    if not normalized_signature.startswith("sha256="):
        normalized_signature = f"sha256={normalized_signature}"
    if not secrets.compare_digest(normalized_signature, expected):
        raise IdentityContextError("signature_mismatch")

    current_time = now or datetime.now(timezone.utc)
    payload = _decode_identity_payload(encoded_payload)
    expires_at = _parse_identity_expiration(payload.get("exp"), current_time)
    context = {
        "role": normalize_signed_role(payload.get("role")),
        "resource_scope": normalize_resource_scope(payload.get("resource_scope")),
        "college_scope": normalize_college_scope(payload.get("college_scope")),
        "subject": str(payload.get("sub") or "").strip()[:120],
        "expires_at": expires_at.isoformat(timespec="seconds"),
    }
    return context


def build_signed_identity_headers(payload: dict[str, Any], secret: str) -> dict[str, str]:
    encoded_payload = encode_identity_payload(payload)
    return {
        "X-Zhifutong-Identity": encoded_payload,
        "X-Zhifutong-Identity-Signature": sign_identity_payload(encoded_payload, secret),
    }


def resolve_signed_identity_context(request: Request) -> Optional[dict[str, Any]]:
    if getattr(request.state, "_identity_context_checked", False):
        return getattr(request.state, "identity_context", None)

    request.state._identity_context_checked = True
    encoded_payload = request.headers.get(IDENTITY_CONTEXT_HEADER, "").strip()
    signature = request.headers.get(IDENTITY_CONTEXT_SIGNATURE_HEADER, "").strip()
    if not encoded_payload and not signature:
        request.state.identity_context = None
        return None

    context = verify_identity_context(
        encoded_payload,
        signature,
        getattr(settings, "identity_context_secret", ""),
    )
    request.state.identity_context = context
    return context


def trust_request_authorization_context() -> bool:
    """Whether role/scope headers or query params may affect authorization."""

    return bool(
        not settings.api_auth_enabled
        or getattr(settings, "trust_proxy_headers", False)
    )


def resolve_request_role(request: Request) -> str:
    identity_context = getattr(request.state, "identity_context", None)
    if isinstance(identity_context, dict) and identity_context.get("role"):
        return normalize_role(identity_context["role"])

    role = getattr(
        settings,
        "default_role",
        "employment_admin",
    )
    if trust_request_authorization_context():
        role = request.headers.get("x-zhifutong-role") or role
    return normalize_role(role)


async def require_audit_reader(request: Request) -> str:
    audit_resource = "audit.summary" if request.url.path == "/audit/summary" else "audit.events"

    if not settings.api_auth_enabled:
        audit_event(
            "auth.failed",
            request=request,
            status_code=status.HTTP_401_UNAUTHORIZED,
            reason="api_token_not_configured",
            resource=audit_resource,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="审计日志查询需要先配置 API token。",
            headers={"WWW-Authenticate": "Bearer"},
        )

    await require_api_token(request)
    role = getattr(request.state, "role", None) or resolve_request_role(request)
    request.state.role = role

    if role not in AUDIT_READER_ROLES:
        audit_event(
            "rbac.denied",
            request=request,
            status_code=status.HTTP_403_FORBIDDEN,
            required_roles=sorted(AUDIT_READER_ROLES),
            role=role,
            resource=audit_resource,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="当前角色无权查看审计日志。",
        )

    return role


def can_analyze_scoped_colleges(role: str) -> bool:
    return normalize_role(role) in SCOPED_FILE_ROLES


async def require_employment_analysis_access(request: Request) -> str:
    await require_api_token(request)
    role = getattr(request.state, "role", None) or resolve_request_role(request)
    request.state.role = role

    if role in EMPLOYMENT_MANAGER_ROLES:
        return role

    if can_analyze_scoped_colleges(role) and resolve_request_college_scope(request):
        return role

    audit_event(
        "rbac.denied",
        request=request,
        status_code=status.HTTP_403_FORBIDDEN,
        required_roles=sorted(EMPLOYMENT_MANAGER_ROLES | {"college_operator_with_college_scope"}),
        role=role,
        resource="excel.analyze",
    )
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="当前角色无权生成全量就业分析，请使用授权学院范围。",
    )


async def require_consult_manager(request: Request) -> str:
    await require_api_token(request)
    role = getattr(request.state, "role", None) or resolve_request_role(request)
    request.state.role = role

    if role in CONSULT_MANAGER_ROLES:
        return role

    audit_event(
        "rbac.denied",
        request=request,
        status_code=status.HTTP_403_FORBIDDEN,
        required_roles=sorted(CONSULT_MANAGER_ROLES),
        role=role,
        resource="consult.import",
    )
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="当前角色无权导入咨询知识库，请使用知识管理员或管理员角色。",
    )


def audit_file_ref(filename: Any) -> dict[str, Any]:
    safe_name = Path(str(filename or "")).name
    suffix = Path(safe_name).suffix.lower()
    digest = sha256(safe_name.encode("utf-8")).hexdigest()[:16] if safe_name else ""
    return {
        "suffix": suffix,
        "name_hash": digest,
        "name_length": len(safe_name),
    }


def audit_scope_ref(scope: Any) -> dict[str, Any]:
    safe_scope = str(scope or "").strip()
    digest = sha256(safe_scope.encode("utf-8")).hexdigest()[:16] if safe_scope else ""
    return {
        "scope_hash": digest,
        "scope_length": len(safe_scope),
        "present": bool(safe_scope),
    }


def normalize_resource_scope(value: Any) -> str:
    normalized = str(value or "").strip().lower()
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized[:160]


def resolve_request_resource_scope(request: Request) -> str:
    identity_context = getattr(request.state, "identity_context", None)
    if isinstance(identity_context, dict):
        return normalize_resource_scope(identity_context.get("resource_scope"))

    if not trust_request_authorization_context():
        return ""
    return normalize_resource_scope(
        request.headers.get("x-zhifutong-resource-scope")
        or request.query_params.get("resource_scope")
        or ""
    )


def resolve_request_college_scope(request: Request) -> tuple[str, ...]:
    identity_context = getattr(request.state, "identity_context", None)
    if isinstance(identity_context, dict):
        return normalize_college_scope(identity_context.get("college_scope"))

    if not trust_request_authorization_context():
        return ()
    value = (
        request.headers.get("x-zhifutong-college-scope")
        or request.query_params.get("college_scope")
        or ""
    )
    colleges = []
    for item in str(value).split(","):
        college = item.strip()
        if college and college not in colleges:
            colleges.append(college)
    return tuple(colleges[:20])


def can_manage_all_files(role: str) -> bool:
    return normalize_role(role) in EMPLOYMENT_MANAGER_ROLES


def can_access_file_metadata(role: str, request_scope: str, metadata: Optional[dict[str, Any]]) -> bool:
    normalized_role = normalize_role(role)
    if can_manage_all_files(normalized_role):
        return True
    if normalized_role not in SCOPED_FILE_ROLES or not metadata:
        return False
    metadata_scope = normalize_resource_scope(metadata.get("resource_scope"))
    return bool(request_scope and metadata_scope and request_scope == metadata_scope)


def sanitize_audit_metadata(value: Any) -> Any:
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            safe_key = str(key)
            if safe_key.lower() in SENSITIVE_AUDIT_KEYS:
                result[safe_key] = "[redacted]"
            elif safe_key.lower() in AUDIT_FILENAME_KEYS or safe_key.lower().endswith("_filename"):
                result[safe_key] = audit_file_ref(item)
            elif safe_key.lower() in AUDIT_SCOPE_KEYS:
                result[safe_key] = audit_scope_ref(item)
            else:
                result[safe_key] = sanitize_audit_metadata(item)
        return result
    if isinstance(value, Path):
        return audit_file_ref(value.name)
    if isinstance(value, (list, tuple, set)):
        return [sanitize_audit_metadata(item) for item in value]
    if isinstance(value, str):
        return redact_sensitive_text(value)
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return redact_sensitive_text(str(value))


async def require_api_token(request: Request) -> None:
    if not settings.api_auth_enabled:
        request.state.role = resolve_request_role(request)
        return

    auth_header = request.headers.get("authorization", "").strip()
    token = request.headers.get("x-api-token", "").strip()

    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()

    if not token:
        token = (request.query_params.get("api_token") or "").strip()

    if not secrets.compare_digest(token, settings.api_token):
        audit_event("auth.failed", request=request, status_code=status.HTTP_401_UNAUTHORIZED)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未授权访问，请提供有效 API token。",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        resolve_signed_identity_context(request)
    except IdentityContextError as exc:
        audit_event(
            "auth.failed",
            request=request,
            status_code=status.HTTP_401_UNAUTHORIZED,
            reason="signed_identity_context_invalid",
            identity_context_error=exc.reason,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="身份上下文签名无效或已过期。",
            headers={"WWW-Authenticate": "Bearer"},
        )

    request.state.role = resolve_request_role(request)


def normalize_audit_limit(limit: Any) -> int:
    try:
        parsed = int(limit)
    except (TypeError, ValueError):
        parsed = 50
    return max(1, min(parsed, AUDIT_MAX_LIMIT))


def normalize_audit_window_days(window_days: Any) -> int:
    try:
        parsed = int(window_days)
    except (TypeError, ValueError):
        parsed = 7
    return max(1, min(parsed, 90))


def sanitize_audit_record(record: dict[str, Any]) -> dict[str, Any]:
    allowed_fields = {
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
    safe_record = {
        key: sanitize_audit_metadata(value)
        for key, value in record.items()
        if key in allowed_fields and value is not None
    }
    if "metadata" not in safe_record:
        safe_record["metadata"] = {}
    return safe_record


def load_audit_records(event: Optional[str] = None) -> list[dict[str, Any]]:
    log_path = getattr(settings, "audit_log_file", None)
    if log_path is None or not log_path.exists():
        return []

    wanted_event = str(event).strip() if event else ""
    records = []
    for line in log_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if wanted_event and record.get("event") != wanted_event:
            continue
        records.append(sanitize_audit_record(record))

    return records


def read_audit_events(event: Optional[str] = None, limit: Any = 50) -> list[dict[str, Any]]:
    records = load_audit_records(event=event)
    return list(reversed(records[-normalize_audit_limit(limit):]))


def _counter_items(counter: Counter, limit: int = 10) -> list[dict[str, Any]]:
    return [
        {"key": str(key), "count": int(count)}
        for key, count in counter.most_common(limit)
    ]


def _safe_status_code(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def summarize_audit_events(window_days: Any = 7) -> dict[str, Any]:
    normalized_window = normalize_audit_window_days(window_days)
    cutoff = datetime.now() - timedelta(days=normalized_window)

    records = []
    for record in load_audit_records():
        timestamp_text = str(record.get("timestamp", ""))
        try:
            timestamp = datetime.fromisoformat(timestamp_text)
        except ValueError:
            continue
        if timestamp >= cutoff:
            records.append(record)

    event_counter = Counter(record.get("event", "unknown") for record in records)
    status_counter = Counter(str(record.get("status_code", "none")) for record in records)
    actor_counter = Counter(record.get("actor", "unknown") for record in records)
    role_counter = Counter(record.get("role", "unknown") for record in records)
    path_counter = Counter(record.get("path", "none") for record in records)
    denied_counter = Counter(
        record.get("event", "unknown")
        for record in records
        if record.get("event") in {"auth.failed", "rbac.denied", "download.denied"}
        or _safe_status_code(record.get("status_code")) in {401, 403}
    )
    timestamps = [str(record.get("timestamp")) for record in records if record.get("timestamp")]

    return {
        "window_days": normalized_window,
        "total_events": len(records),
        "earliest_timestamp": min(timestamps) if timestamps else None,
        "latest_timestamp": max(timestamps) if timestamps else None,
        "by_event": _counter_items(event_counter),
        "by_status_code": _counter_items(status_counter),
        "by_actor": _counter_items(actor_counter),
        "by_role": _counter_items(role_counter),
        "top_paths": _counter_items(path_counter),
        "denied_events": _counter_items(denied_counter),
    }


def cleanup_expired_audit_events(now: Optional[datetime] = None) -> int:
    retention_days = getattr(settings, "audit_retention_days", 30)
    if retention_days <= 0:
        return 0

    log_path = getattr(settings, "audit_log_file", None)
    if log_path is None or not log_path.exists():
        return 0

    cutoff = (now or datetime.now()) - timedelta(days=retention_days)
    kept_lines = []
    removed = 0

    for line in log_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
            timestamp = datetime.fromisoformat(str(record.get("timestamp", "")))
        except (json.JSONDecodeError, ValueError):
            removed += 1
            continue

        if timestamp < cutoff:
            removed += 1
            continue

        kept_lines.append(json.dumps(sanitize_audit_record(record), ensure_ascii=False, sort_keys=True))

    content = "\n".join(kept_lines)
    log_path.write_text(f"{content}\n" if content else "", encoding="utf-8")
    return removed


def public_error(message: str, status_code: int = 400, error_code: str = "") -> JSONResponse:
    content = {"status": "error", "message": message}
    if error_code:
        content["error_code"] = error_code
    return JSONResponse(
        status_code=status_code,
        content=content,
    )


def validate_upload_filename(filename: str) -> None:
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_UPLOAD_SUFFIXES:
        raise PublicError(
            f"文件格式不支持：{filename}。请上传 .xlsx 或 .xls 文件。",
            error_code="UPLOAD_UNSUPPORTED_FILE_TYPE",
        )


def validate_consult_upload_filename(filename: str) -> str:
    """校验咨询知识库上传文件名后缀，返回安全文件名（去除路径分量）。"""

    safe_name = Path(filename or "").name
    suffix = Path(safe_name).suffix.lower()
    if not safe_name or suffix not in ALLOWED_CONSULT_UPLOAD_SUFFIXES:
        raise PublicError(
            f"文件格式不支持：{filename}。请上传 .docx/.pdf/.txt/.md 文件。"
        )
    return safe_name


def validate_upload_size(file_bytes: bytes) -> None:
    if not file_bytes:
        raise PublicError("上传文件为空，请重新上传 Excel 文件。", error_code="UPLOAD_EMPTY_FILE")
    if len(file_bytes) > settings.max_upload_size_bytes:
        raise PublicError(
            f"上传文件过大，当前限制为 {settings.max_upload_size_mb} MB。",
            error_code="UPLOAD_FILE_TOO_LARGE",
            status_code=413,
        )


def validate_excel_file_content(filename: str, file_bytes: bytes) -> None:
    suffix = Path(filename).suffix.lower()
    if suffix == ".xlsx":
        try:
            with zipfile.ZipFile(BytesIO(file_bytes)) as workbook:
                names = set(workbook.namelist())
        except zipfile.BadZipFile as exc:
            raise PublicError(
                "文件内容不是有效 Excel，请上传未损坏的 .xlsx 或 .xls 文件。",
                error_code="UPLOAD_INVALID_EXCEL_CONTENT",
            ) from exc
        if "[Content_Types].xml" not in names or "xl/workbook.xml" not in names:
            raise PublicError(
                "文件内容不是有效 Excel，请上传未损坏的 .xlsx 或 .xls 文件。",
                error_code="UPLOAD_INVALID_EXCEL_CONTENT",
            )
        return

    if suffix == ".xls":
        ole2_header = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
        if not file_bytes.startswith(ole2_header):
            raise PublicError(
                "文件内容不是有效 Excel，请上传未损坏的 .xlsx 或 .xls 文件。",
                error_code="UPLOAD_INVALID_EXCEL_CONTENT",
            )
        return

    raise PublicError(
        f"文件格式不支持：{filename}。请上传 .xlsx 或 .xls 文件。",
        error_code="UPLOAD_UNSUPPORTED_FILE_TYPE",
    )


def resolve_output_file(
    filename: str,
    allowed_names: Optional[set[str]] = None,
    allow_historical: bool = False,
) -> Path:
    safe_name = Path(filename).name
    path = (settings.output_dir / safe_name).resolve()
    output_root = settings.output_dir.resolve()

    if output_root not in path.parents and path != output_root:
        raise PublicError("文件路径不合法。", error_code="OUTPUT_INVALID_PATH", status_code=403)

    if path.suffix.lower() not in PUBLIC_OUTPUT_SUFFIXES:
        raise PublicError("该文件类型不允许下载。", error_code="OUTPUT_UNSUPPORTED_FILE_TYPE", status_code=403)

    if not allow_historical and (not allowed_names or safe_name not in allowed_names):
        raise PublicError(
            "只允许下载本次服务会话生成的文件。",
            error_code="OUTPUT_FILE_FORBIDDEN",
            status_code=403,
        )

    if not path.exists() or not path.is_file():
        raise FileNotFoundError(safe_name)

    return path


def is_public_output(path: Path, prefixes: Iterable[str] = GENERATED_PREFIXES) -> bool:
    if path.name in KEEP_OUTPUT_NAMES:
        return False
    if not path.is_file():
        return False
    if path.suffix.lower() not in PUBLIC_OUTPUT_SUFFIXES:
        return False
    return any(path.name.startswith(prefix) for prefix in prefixes)


def guess_content_type(path: Path) -> str:
    suffix = path.suffix.lower()
    return CONTENT_TYPES.get(
        suffix,
        mimetypes.guess_type(path.name)[0] or "application/octet-stream",
    )


def safe_error_response(exc: Exception, error_detail: Optional[str] = None) -> JSONResponse:
    content = {
        "status": "error",
        "message": str(exc) if isinstance(exc, PublicError) else "服务处理失败，请检查上传内容或稍后重试。",
    }
    if isinstance(exc, PublicError) and exc.error_code:
        content["error_code"] = exc.error_code
    if settings.debug_errors and error_detail:
        content["error_detail"] = error_detail

    status_code = exc.status_code if isinstance(exc, PublicError) else 400
    return JSONResponse(status_code=status_code, content=content)


def cleanup_expired_outputs(now: Optional[datetime] = None) -> int:
    ttl_hours = settings.output_ttl_hours
    if ttl_hours <= 0:
        return 0

    cutoff = (now or datetime.now()) - timedelta(hours=ttl_hours)
    removed = 0

    for path in settings.output_dir.iterdir():
        if path.name in KEEP_OUTPUT_NAMES or not is_public_output(path):
            continue
        try:
            modified_at = datetime.fromtimestamp(path.stat().st_mtime)
            if modified_at < cutoff:
                path.unlink()
                removed += 1
        except OSError:
            continue

    return removed


def is_sensitive_field(field_name: Any) -> bool:
    text = str(field_name or "").strip().lower()
    if not text:
        return False
    return any(keyword.lower() in text for keyword in SENSITIVE_FIELD_KEYWORDS)


def mask_sensitive_value(value: Any) -> Any:
    if pd.isna(value):
        return value

    text = str(value)
    if not text:
        return text

    text = ID_CARD_RE.sub(lambda match: match.group(0)[:4] + "*" * 10 + match.group(0)[-4:], text)
    text = PHONE_RE.sub(lambda match: match.group(0)[:3] + "****" + match.group(0)[-4:], text)
    text = EMAIL_RE.sub(lambda match: _mask_email(match.group(0)), text)
    text = STUDENT_ID_RE.sub(lambda match: match.group(0)[:4] + "*" * max(len(match.group(0)) - 6, 4) + match.group(0)[-2:], text)
    return text


def _mask_email(value: str) -> str:
    name, domain = value.split("@", 1)
    if len(name) <= 2:
        return f"{name[:1]}*@{domain}"
    return f"{name[:2]}***@{domain}"


def redact_dataframe(
    df: pd.DataFrame,
    allowed_columns: Optional[Iterable[str]] = None,
) -> pd.DataFrame:
    result = df.copy()

    if allowed_columns is not None:
        wanted = [column for column in allowed_columns if column in result.columns]
        result = result[wanted]

    for column in result.columns:
        if is_sensitive_field(column):
            result[column] = result[column].apply(mask_sensitive_value)

    object_columns = result.select_dtypes(include=["object"]).columns
    for column in object_columns:
        if not is_sensitive_field(column):
            result[column] = result[column].apply(mask_sensitive_value)

    return result


def escape_spreadsheet_formula_value(value: Any) -> Any:
    if pd.isna(value) or not isinstance(value, str):
        return value

    stripped = value.lstrip()
    if not stripped:
        return value

    if stripped.startswith(FORMULA_PREFIXES):
        return "'" + value

    return value


def sanitize_dataframe_for_excel(df: pd.DataFrame) -> pd.DataFrame:
    result = df.copy()

    for column in result.select_dtypes(include=["object"]).columns:
        result[column] = result[column].map(escape_spreadsheet_formula_value)

    return result


def detect_sensitive_text(text: str) -> list[str]:
    findings = []
    if PHONE_RE.search(text):
        findings.append("phone")
    if ID_CARD_RE.search(text):
        findings.append("id_card")
    if EMAIL_RE.search(text):
        findings.append("email")
    if STUDENT_ID_RE.search(text):
        findings.append("student_id")
    if re.search(r"(姓名|我叫|学生姓名)[:：]?\s*[\u4e00-\u9fff]{2,4}", text):
        findings.append("name")
    return sorted(set(findings))


def redact_sensitive_text(text: str) -> str:
    return str(mask_sensitive_value(text))


def redact_or_block_llm_text(text: str) -> dict[str, Any]:
    """Return a safe LLM payload by redacting detectable personal identifiers."""

    original = str(text or "")
    fields = detect_sensitive_text(original)
    redacted = redact_sensitive_text(original)
    contains_sensitive_data = bool(fields)
    action = "redacted" if contains_sensitive_data else "none"

    return {
        "status": action if contains_sensitive_data else "clean",
        "text": redacted,
        "redaction": {
            "contains_sensitive_data": contains_sensitive_data,
            "action": action,
            "redacted_fields": fields,
            "types": fields,
            "message": (
                "已在进入外部 LLM 前对文本中的个人敏感信息做脱敏处理。"
                if contains_sensitive_data
                else ""
            ),
        },
    }


def guard_llm_prompt(prompt: str) -> dict[str, Any]:
    """Prepare generated prompt text for external LLM nodes."""

    guarded = redact_or_block_llm_text(prompt)
    return {
        "text": guarded["text"],
        "redaction": guarded["redaction"],
        "status": guarded["status"],
    }
