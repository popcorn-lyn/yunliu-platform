#!/usr/bin/env python3
"""Generate signed Zhifutong identity context headers for trusted gateways."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from zhifutong.security import build_signed_identity_headers, normalize_signed_role  # noqa: E402


DEFAULT_SECRET_ENV = "ZHIFUTONG_IDENTITY_CONTEXT_SECRET"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate signed X-Zhifutong-Identity headers without printing the signing secret."
    )
    parser.add_argument("--role", required=True, help="One of admin, employment_admin, college_operator, consult_admin, auditor.")
    parser.add_argument("--subject", default="", help="Stable gateway user id or staff id; avoid direct personal contact data.")
    parser.add_argument("--resource-scope", default="", help="ASCII resource scope, for example college:computer:2026.")
    parser.add_argument(
        "--college-scope",
        action="append",
        default=[],
        help="Authorized college name. Repeat for multiple colleges, or pass comma-separated values.",
    )
    parser.add_argument("--ttl-minutes", type=int, default=60, help="Signed context lifetime, max 1440 minutes.")
    parser.add_argument("--secret-env", default=DEFAULT_SECRET_ENV, help="Environment variable containing the signing secret.")
    return parser.parse_args()


def normalize_college_args(values: list[str]) -> list[str]:
    colleges: list[str] = []
    for value in values:
        for item in str(value or "").split(","):
            college = item.strip()
            if college and college not in colleges:
                colleges.append(college)
    return colleges[:20]


def main() -> int:
    args = parse_args()
    secret = os.getenv(args.secret_env, "").strip()
    if not secret:
        print(f"{args.secret_env} is required and must be kept outside shell history.", file=sys.stderr)
        return 1
    if args.ttl_minutes < 1 or args.ttl_minutes > 1440:
        print("--ttl-minutes must be between 1 and 1440.", file=sys.stderr)
        return 1

    try:
        role = normalize_signed_role(args.role)
    except Exception:
        print(f"unsupported role: {args.role}", file=sys.stderr)
        return 1

    expires_at = datetime.now(timezone.utc) + timedelta(minutes=args.ttl_minutes)
    payload = {
        "role": role,
        "sub": args.subject.strip(),
        "resource_scope": args.resource_scope.strip(),
        "college_scope": normalize_college_args(args.college_scope),
        "exp": expires_at.isoformat(timespec="seconds").replace("+00:00", "Z"),
    }
    headers = build_signed_identity_headers(payload, secret)
    print(json.dumps({"payload": payload, "headers": headers}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
