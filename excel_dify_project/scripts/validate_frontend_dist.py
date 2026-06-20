#!/usr/bin/env python3
"""Validate the built Vue frontend dist before release."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIST = PROJECT_ROOT / "frontend" / "dist"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from zhifutong.frontend_dist import DEFAULT_MOUNT_PATH, validate_frontend_dist  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate the built Zhifutong Vue frontend dist.")
    parser.add_argument("--dist", type=Path, default=DEFAULT_DIST, help="Path to frontend/dist.")
    parser.add_argument("--mount-path", default=DEFAULT_MOUNT_PATH, help="FastAPI mount path for the SPA.")
    args = parser.parse_args()

    findings = validate_frontend_dist(args.dist, mount_path=args.mount_path)
    if findings:
        print("Frontend dist validation failed:")
        for finding in findings:
            print(f"- {finding.format()}")
        return 1

    print(f"Frontend dist validation passed: {args.dist}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
