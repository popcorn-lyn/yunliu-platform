#!/usr/bin/env python3
"""Validate the Zhifutong platform identity gateway contract."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Iterable


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
DEFAULT_CONTRACT = REPO_ROOT / "docs" / "platform" / "identity_gateway_contract.json"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from zhifutong.security import (  # noqa: E402
    IDENTITY_CONTEXT_HEADER,
    IDENTITY_CONTEXT_MAX_TTL_SECONDS,
    IDENTITY_CONTEXT_SIGNATURE_HEADER,
    VALID_ROLES,
)


SENSITIVE_VALUE_PATTERNS = {
    "literal_bearer_token": re.compile(
        r"Bearer\s+(?!(?:\$\{|\{\{|<token>|replace-with-a-real-secret))[A-Za-z0-9._~+/=-]{12,}",
        re.IGNORECASE,
    ),
    "api_token_assignment": re.compile(r"ZHIFUTONG_API_TOKEN\s*=\s*(?!\$\{|<|replace-with)\S+", re.IGNORECASE),
    "identity_secret_assignment": re.compile(
        r"ZHIFUTONG_IDENTITY_CONTEXT_SECRET\s*=\s*(?!\$\{|<|replace-with)\S+",
        re.IGNORECASE,
    ),
    "private_key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
}


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def flatten_strings(value: Any, prefix: str = "$") -> Iterable[tuple[str, str]]:
    if isinstance(value, str):
        yield prefix, value
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from flatten_strings(item, f"{prefix}[{index}]")
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from flatten_strings(item, f"{prefix}.{key}")


def scan_sensitive_strings(value: Any, errors: list[str]) -> None:
    for path, text in flatten_strings(value):
        for label, pattern in SENSITIVE_VALUE_PATTERNS.items():
            if pattern.search(text):
                errors.append(f"{path} contains sensitive-looking value: {label}")


def require_bool(data: dict[str, Any], key: str, expected: bool, errors: list[str], prefix: str) -> None:
    if data.get(key) is not expected:
        errors.append(f"{prefix}.{key} must be {str(expected).lower()}")


def validate_identity_gateway_contract(contract_path: Path = DEFAULT_CONTRACT) -> list[str]:
    errors: list[str] = []
    contract = load_json(contract_path)

    if contract.get("schema_version") != "zhifutong.identity_gateway_contract.v1":
        errors.append("schema_version must be zhifutong.identity_gateway_contract.v1")

    backend = contract.get("backend_requirements", {})
    if not isinstance(backend, dict):
        errors.append("backend_requirements must be an object")
        backend = {}
    require_bool(backend, "api_token_required", True, errors, "backend_requirements")
    require_bool(backend, "identity_secret_required_for_public_or_platform", True, errors, "backend_requirements")
    require_bool(backend, "trust_proxy_headers_default", False, errors, "backend_requirements")
    if backend.get("identity_secret_env") != "ZHIFUTONG_IDENTITY_CONTEXT_SECRET":
        errors.append("backend_requirements.identity_secret_env must be ZHIFUTONG_IDENTITY_CONTEXT_SECRET")
    if "Bearer ${ZHIFUTONG_API_TOKEN}" not in str(backend.get("api_token_transport", "")):
        errors.append("backend_requirements.api_token_transport must reference Bearer ${ZHIFUTONG_API_TOKEN}")

    context = contract.get("signed_identity_context", {})
    if not isinstance(context, dict):
        errors.append("signed_identity_context must be an object")
        context = {}
    if str(context.get("payload_header", "")).lower() != IDENTITY_CONTEXT_HEADER:
        errors.append(f"signed_identity_context.payload_header must match {IDENTITY_CONTEXT_HEADER}")
    if str(context.get("signature_header", "")).lower() != IDENTITY_CONTEXT_SIGNATURE_HEADER:
        errors.append(f"signed_identity_context.signature_header must match {IDENTITY_CONTEXT_SIGNATURE_HEADER}")
    if context.get("signature_algorithm") != "hmac_sha256":
        errors.append("signed_identity_context.signature_algorithm must be hmac_sha256")
    if context.get("signature_format") != "sha256=<hex>":
        errors.append("signed_identity_context.signature_format must be sha256=<hex>")
    if context.get("max_ttl_seconds") != IDENTITY_CONTEXT_MAX_TTL_SECONDS:
        errors.append(f"signed_identity_context.max_ttl_seconds must be {IDENTITY_CONTEXT_MAX_TTL_SECONDS}")
    required_fields = set(context.get("required_payload_fields", []))
    if {"role", "exp"} - required_fields:
        errors.append("signed_identity_context.required_payload_fields must include role and exp")

    payload_fields = context.get("payload_fields", {})
    if not isinstance(payload_fields, dict):
        errors.append("signed_identity_context.payload_fields must be an object")
        payload_fields = {}
    role_field = payload_fields.get("role", {})
    allowed_roles = set(role_field.get("allowed_values", [])) if isinstance(role_field, dict) else set()
    if allowed_roles != VALID_ROLES:
        errors.append("payload_fields.role.allowed_values must match backend VALID_ROLES")
    exp_field = payload_fields.get("exp", {})
    if not isinstance(exp_field, dict) or exp_field.get("max_ttl_seconds") != IDENTITY_CONTEXT_MAX_TTL_SECONDS:
        errors.append("payload_fields.exp.max_ttl_seconds must match backend max TTL")
    for field in ("sub", "college_scope", "resource_scope"):
        if field not in payload_fields:
            errors.append(f"payload_fields must document {field}")

    roles = contract.get("roles", [])
    if not isinstance(roles, list):
        errors.append("roles must be a list")
        roles = []
    role_ids = {str(role.get("id", "")) for role in roles if isinstance(role, dict)}
    if role_ids != VALID_ROLES:
        errors.append("roles must cover backend VALID_ROLES exactly")
    for role in roles:
        if not isinstance(role, dict):
            errors.append("roles entries must be objects")
            continue
        role_id = str(role.get("id", ""))
        if not role.get("label"):
            errors.append(f"roles.{role_id}.label is required")
        if not isinstance(role.get("permissions"), list) or not role.get("permissions"):
            errors.append(f"roles.{role_id}.permissions must be a non-empty list")
        if role_id == "college_operator":
            if role.get("requires_college_scope") is not True:
                errors.append("roles.college_operator.requires_college_scope must be true")
            if role.get("requires_resource_scope") is not True:
                errors.append("roles.college_operator.requires_resource_scope must be true")

    security_checks = contract.get("gateway_security_checks", [])
    if not isinstance(security_checks, list):
        errors.append("gateway_security_checks must be a list")
        security_checks = []
    security_ids = {str(item.get("id", "")) for item in security_checks if isinstance(item, dict)}
    required_security_ids = {
        "strip_client_supplied_identity_headers",
        "store_secrets_in_platform_secret_manager",
        "short_lived_context",
        "reject_invalid_context",
        "do_not_enable_trust_proxy_headers_publicly",
    }
    missing_security_ids = required_security_ids - security_ids
    if missing_security_ids:
        errors.append("gateway_security_checks missing ids: " + ", ".join(sorted(missing_security_ids)))

    commands = "\n".join(str(command) for command in contract.get("verification_commands", []))
    for expected in (
        "validate_identity_gateway_contract.py",
        "audit_deployment_config.py --profile platform",
        "sign_identity_context.py",
    ):
        if expected not in commands:
            errors.append(f"verification_commands must include {expected}")

    if contract.get("does_not_include_secret_values") is not True:
        errors.append("does_not_include_secret_values must be true")
    scan_sensitive_strings(contract, errors)
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Zhifutong identity gateway contract.")
    parser.add_argument("--contract", type=Path, default=DEFAULT_CONTRACT)
    args = parser.parse_args()

    try:
        errors = validate_identity_gateway_contract(args.contract)
    except Exception as exc:
        print(f"identity gateway contract validation failed: {exc}", file=sys.stderr)
        return 1

    if errors:
        print("Identity gateway contract validation failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    print("Identity gateway contract validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
