#!/usr/bin/env python3
"""Audit Zhifutong deployment environment for safety risks."""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
DEFAULT_OUTPUT = Path("/tmp/zhifutong_deployment_config_audit.json")

PROFILES = {"local", "public", "platform"}
PLACEHOLDER_TOKENS = {
    "replace-with-a-real-secret",
    "secret-token",
    "expected-token",
    "wrong-token",
    "token",
    "changeme",
    "change-me",
    "demo-token",
    "test-token",
}
ALLOWED_ROLES = {"admin", "employment_admin", "college_operator", "consult_admin", "auditor"}
REQUIRED_PLATFORM_CORS_HOST = "chat.dlut.edu.cn"


@dataclass(frozen=True)
class Finding:
    check_id: str
    label: str
    status: str
    details: dict[str, Any]


def parse_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            values[key] = value
    return values


def load_env(env_file: Path | None = None) -> dict[str, str]:
    values = dict(os.environ)
    if env_file:
        values.update(parse_env_file(env_file))
    return values


def env_value(env: dict[str, str], name: str, default: str = "") -> str:
    return env.get(name, default).strip()


def bool_value(env: dict[str, str], name: str, default: bool = False) -> bool:
    value = env_value(env, name)
    if not value:
        return default
    return value.lower() in {"1", "true", "yes", "on"}


def int_value(env: dict[str, str], name: str, default: int) -> int:
    value = env_value(env, name)
    if not value:
        return default
    try:
        return int(value)
    except ValueError:
        return default


def csv_values(env: dict[str, str], name: str, default: str) -> list[str]:
    return [item.strip() for item in env_value(env, name, default).split(",") if item.strip()]


def make_finding(check_id: str, label: str, status: str, details: dict[str, Any] | None = None) -> Finding:
    return Finding(check_id=check_id, label=label, status=status, details=details or {})


def audit_api_token(env: dict[str, str], profile: str) -> Finding:
    token = env_value(env, "ZHIFUTONG_API_TOKEN")
    if not token:
        status = "warn" if profile == "local" else "fail"
        return make_finding(
            "api_token",
            "API token 配置",
            status,
            {
                "configured": False,
                "reason": "local_demo_compatible" if profile == "local" else "required_for_public_or_platform",
            },
        )

    token_lower = token.lower()
    if token_lower in PLACEHOLDER_TOKENS or "replace" in token_lower or "example" in token_lower:
        return make_finding(
            "api_token",
            "API token 配置",
            "fail",
            {"configured": True, "placeholder_like": True, "length": len(token)},
        )
    if len(token) < 16:
        return make_finding(
            "api_token",
            "API token 配置",
            "fail" if profile != "local" else "warn",
            {"configured": True, "placeholder_like": False, "length": len(token), "reason": "too_short"},
        )
    return make_finding(
        "api_token",
        "API token 配置",
        "pass",
        {"configured": True, "placeholder_like": False, "length": len(token)},
    )


def audit_identity_context_secret(env: dict[str, str], profile: str) -> Finding:
    secret = env_value(env, "ZHIFUTONG_IDENTITY_CONTEXT_SECRET")
    if not secret:
        status = "pass" if profile == "local" else "fail"
        return make_finding(
            "identity_context_secret",
            "签名身份上下文密钥",
            status,
            {
                "configured": False,
                "reason": "optional_for_local_demo" if profile == "local" else "required_for_platform_identity_context",
            },
        )

    secret_lower = secret.lower()
    if secret_lower in PLACEHOLDER_TOKENS or "replace" in secret_lower or "example" in secret_lower:
        return make_finding(
            "identity_context_secret",
            "签名身份上下文密钥",
            "fail",
            {"configured": True, "placeholder_like": True, "length": len(secret)},
        )
    if len(secret) < 32:
        return make_finding(
            "identity_context_secret",
            "签名身份上下文密钥",
            "fail" if profile != "local" else "warn",
            {"configured": True, "placeholder_like": False, "length": len(secret), "reason": "too_short"},
        )
    return make_finding(
        "identity_context_secret",
        "签名身份上下文密钥",
        "pass",
        {"configured": True, "placeholder_like": False, "length": len(secret)},
    )


def audit_allowed_origins(env: dict[str, str], profile: str) -> Finding:
    origins = csv_values(
        env,
        "ZHIFUTONG_ALLOWED_ORIGINS",
        "http://127.0.0.1:8010,http://localhost:8010",
    )
    if not origins:
        return make_finding("allowed_origins", "CORS 来源配置", "fail", {"origins": []})
    if "*" in origins:
        return make_finding("allowed_origins", "CORS 来源配置", "fail", {"origins": origins, "reason": "wildcard"})

    parsed = [urlparse(origin) for origin in origins]
    invalid_origins = [
        origin
        for origin, parsed_origin in zip(origins, parsed)
        if (
            not parsed_origin.scheme
            or not parsed_origin.netloc
            or parsed_origin.username
            or parsed_origin.password
            or parsed_origin.query
            or parsed_origin.fragment
            or parsed_origin.path not in {"", "/"}
        )
    ]
    if invalid_origins:
        return make_finding(
            "allowed_origins",
            "CORS 来源配置",
            "fail",
            {
                "origins": origins,
                "reason": "origin_must_be_scheme_host_port_only",
                "invalid_origins": invalid_origins,
            },
        )

    localhost_origins = [
        origin
        for origin, parsed_origin in zip(origins, parsed)
        if parsed_origin.hostname in {"127.0.0.1", "localhost"}
    ]
    non_https = [
        origin
        for origin, parsed_origin in zip(origins, parsed)
        if parsed_origin.scheme != "https"
    ]
    if profile == "local":
        return make_finding(
            "allowed_origins",
            "CORS 来源配置",
            "pass" if len(localhost_origins) == len(origins) else "warn",
            {"origins": origins, "localhost_origins": localhost_origins},
        )

    if localhost_origins:
        return make_finding(
            "allowed_origins",
            "CORS 来源配置",
            "fail",
            {"origins": origins, "reason": "localhost_not_allowed_for_public_profile"},
        )
    if non_https:
        return make_finding(
            "allowed_origins",
            "CORS 来源配置",
            "fail",
            {"origins": origins, "reason": "non_https_origins", "non_https": non_https},
        )
    if profile == "platform" and not any(
        parsed_origin.hostname == REQUIRED_PLATFORM_CORS_HOST
        and parsed_origin.scheme == "https"
        and parsed_origin.port is None
        for parsed_origin in parsed
    ):
        return make_finding(
            "allowed_origins",
            "CORS 来源配置",
            "fail",
            {
                "origins": origins,
                "reason": "platform_origin_missing",
                "required_origin": f"https://{REQUIRED_PLATFORM_CORS_HOST}",
            },
        )
    return make_finding("allowed_origins", "CORS 来源配置", "pass", {"origins": origins})


def audit_boolean_guard(
    env: dict[str, str],
    name: str,
    *,
    label: str,
    expected: bool,
    profile: str,
    fail_public: bool = True,
) -> Finding:
    value = bool_value(env, name, default=False)
    if value is expected:
        return make_finding(name.lower(), label, "pass", {"value": value})
    status = "fail" if profile != "local" and fail_public else "warn"
    return make_finding(name.lower(), label, status, {"value": value, "expected": expected})


def audit_audit_logging(env: dict[str, str], profile: str) -> list[Finding]:
    enabled = bool_value(env, "ZHIFUTONG_AUDIT_LOG_ENABLED", default=True)
    retention = int_value(env, "ZHIFUTONG_AUDIT_RETENTION_DAYS", default=30)
    path = env_value(env, "ZHIFUTONG_AUDIT_LOG_PATH", "logs/audit.log")
    findings = [
        make_finding(
            "audit_log_enabled",
            "审计日志开关",
            "pass" if enabled else ("warn" if profile == "local" else "fail"),
            {"value": enabled},
        )
    ]
    if retention <= 0:
        status = "fail" if profile != "local" else "warn"
    elif retention > 365:
        status = "warn"
    else:
        status = "pass"
    findings.append(
        make_finding(
            "audit_retention_days",
            "审计日志留存天数",
            status,
            {"value": retention, "expected_range": "1..365"},
        )
    )
    findings.append(
        make_finding(
            "audit_log_path",
            "审计日志路径",
            "warn" if Path(path).is_absolute() and profile != "local" else "pass",
            {"path_configured": bool(path), "is_absolute": Path(path).is_absolute()},
        )
    )
    return findings


def audit_upload_and_ttl(env: dict[str, str], profile: str) -> list[Finding]:
    max_upload = int_value(env, "ZHIFUTONG_MAX_UPLOAD_MB", 20)
    ttl = int_value(env, "ZHIFUTONG_OUTPUT_TTL_HOURS", 24)
    if max_upload <= 0:
        upload_status = "fail"
    elif max_upload > 50:
        upload_status = "warn"
    else:
        upload_status = "pass"
    if ttl <= 0:
        ttl_status = "fail" if profile != "local" else "warn"
    elif ttl > 168:
        ttl_status = "warn"
    else:
        ttl_status = "pass"
    return [
        make_finding(
            "max_upload_size",
            "上传大小限制",
            upload_status,
            {"value_mb": max_upload, "recommended_max_mb": 50},
        ),
        make_finding(
            "output_ttl_hours",
            "输出文件保留时间",
            ttl_status,
            {"value_hours": ttl, "recommended_max_hours": 168},
        ),
    ]


def audit_role_and_proxy(env: dict[str, str], profile: str) -> list[Finding]:
    default_role = env_value(env, "ZHIFUTONG_DEFAULT_ROLE", "employment_admin")
    trust_proxy = bool_value(env, "ZHIFUTONG_TRUST_PROXY_HEADERS", default=False)
    role_status = "pass" if default_role in ALLOWED_ROLES else "fail"
    if profile != "local" and default_role == "admin":
        role_status = "warn"
    proxy_status = "pass"
    if trust_proxy:
        proxy_status = "warn" if profile == "local" else "fail"
    return [
        make_finding(
            "default_role",
            "默认角色",
            role_status,
            {"value": default_role, "allowed_roles": sorted(ALLOWED_ROLES)},
        ),
        make_finding(
            "trust_proxy_headers",
            "可信代理 header",
            proxy_status,
            {
                "value": trust_proxy,
                "requirement": "only enable behind a trusted proxy that strips user-supplied role and scope headers",
            },
        ),
    ]


def aggregate_status(findings: list[Finding]) -> str:
    statuses = {finding.status for finding in findings}
    if "fail" in statuses:
        return "failed"
    if "warn" in statuses:
        return "ready_with_warnings"
    return "ready"


def build_audit_report(
    *,
    profile: str,
    env_file: Path | None = None,
) -> dict[str, Any]:
    if profile not in PROFILES:
        raise RuntimeError(f"profile must be one of {sorted(PROFILES)}")
    env = load_env(env_file)
    findings: list[Finding] = [
        audit_api_token(env, profile),
        audit_identity_context_secret(env, profile),
        audit_allowed_origins(env, profile),
        audit_boolean_guard(
            env,
            "ZHIFUTONG_DEBUG_ERRORS",
            label="调试错误输出",
            expected=False,
            profile=profile,
        ),
        audit_boolean_guard(
            env,
            "ZHIFUTONG_EXPORT_RAW_DETAIL",
            label="原始明细导出",
            expected=False,
            profile=profile,
        ),
        audit_boolean_guard(
            env,
            "ZHIFUTONG_ALLOW_HISTORICAL_OUTPUTS",
            label="历史 outputs 暴露",
            expected=False,
            profile=profile,
        ),
    ]
    findings.extend(audit_role_and_proxy(env, profile))
    findings.extend(audit_audit_logging(env, profile))
    findings.extend(audit_upload_and_ttl(env, profile))

    serialized_findings = [finding.__dict__ for finding in findings]
    return {
        "schema_version": "zhifutong.deployment_config_audit.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "profile": profile,
        "env_file": str(env_file) if env_file else "",
        "overall_status": aggregate_status(findings),
        "checks": serialized_findings,
    }


def write_report(report: dict[str, Any], output: Path) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit Zhifutong deployment environment variables.")
    parser.add_argument("--profile", choices=sorted(PROFILES), default="local")
    parser.add_argument("--env-file", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--fail-on-warn",
        action="store_true",
        help="Return non-zero when the audit has warnings as well as failures.",
    )
    args = parser.parse_args()

    try:
        report = build_audit_report(profile=args.profile, env_file=args.env_file)
        write_report(report, args.output)
    except Exception as exc:
        print(f"deployment config audit failed: {exc}", file=sys.stderr)
        return 1

    print(f"Deployment config audit written: {args.output}")
    print(f"Overall status: {report['overall_status']}")
    if report["overall_status"] == "failed":
        return 1
    if args.fail_on_warn and report["overall_status"] == "ready_with_warnings":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
