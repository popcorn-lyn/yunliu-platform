#!/usr/bin/env python3
"""Run the final Zhifutong product gate and build a release package only when ready."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
DEFAULT_EVIDENCE = REPO_ROOT / "platform_evidence" / "evidence.json"
DEFAULT_REMOTE_SMOKE = Path("/tmp/zhifutong_remote_smoke.json")
DEFAULT_READINESS_OUTPUT = Path("/tmp/zhifutong_platform_readiness_final.json")
DEFAULT_GATE_OUTPUT = Path("/tmp/zhifutong_final_product_gate.json")
DEFAULT_POLICY_SOURCES = REPO_ROOT / "docs" / "policy_sources.json"
DEFAULT_POLICY_SYNC_OUTPUT = Path("/tmp/zhifutong_policy_sync_final.json")
RELEASE_CONTENTS_NAME = "RELEASE_CONTENTS.json"
EVIDENCE_JSON_NAME = "evidence.json"
ARCHIVED_REMOTE_SMOKE = "reports/remote_smoke.json"
REMOTE_SMOKE_FILE_NAME = "remote_smoke.json"

Runner = Callable[..., subprocess.CompletedProcess[str]]

API_TOKEN_QUERY_NAME = "api_" + "token"
TOKEN_ENV_NAMES = (
    "ZHIFUTONG_" + "API_TOKEN",
    "ZHIFUTONG_" + "IDENTITY_CONTEXT_SECRET",
    "ZHIFUTONG_" + "LLM_API_KEY",
    "ZHIFUTONG_" + "EMBED_API_KEY",
    "DIFY_" + "API_KEY",
)
TOKEN_ENV_PATTERN = "|".join(re.escape(name) for name in TOKEN_ENV_NAMES)

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

REDACTION_PATTERNS = (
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
        re.compile(r"(--token\s+)[^\s\"'`]+", re.IGNORECASE),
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


def command_text(command: list[str]) -> str:
    return " ".join(command)


def redact_sensitive_text(text: str) -> str:
    redacted = text
    for pattern, replacement in REDACTION_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


def output_tail(text: str, limit: int = 4000) -> str:
    return text[-limit:] if len(text) > limit else text


def run_step(
    step_id: str,
    label: str,
    command: list[str],
    *,
    cwd: Path = PROJECT_ROOT,
    runner: Runner = subprocess.run,
) -> dict[str, Any]:
    result = runner(
        command,
        cwd=cwd,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return {
        "id": step_id,
        "label": label,
        "status": "pass" if result.returncode == 0 else "fail",
        "command": redact_sensitive_text(command_text(command)),
        "returncode": result.returncode,
        "stdout_tail": output_tail(redact_sensitive_text(result.stdout)),
        "stderr_tail": output_tail(redact_sensitive_text(result.stderr)),
    }


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_release_path(stdout: str) -> str:
    for line in stdout.splitlines():
        if line.startswith("Release package written:"):
            return line.split(":", 1)[1].strip()
    return ""


def load_release_metadata(release_package: str) -> dict[str, Any]:
    package_path = Path(release_package)
    with zipfile.ZipFile(package_path) as archive:
        metadata_names = [
            name for name in archive.namelist() if name.endswith("/" + RELEASE_CONTENTS_NAME)
        ]
        if len(metadata_names) != 1:
            raise RuntimeError(f"release zip must contain exactly one {RELEASE_CONTENTS_NAME}")
        metadata = json.loads(archive.read(metadata_names[0]).decode("utf-8"))
    if not isinstance(metadata, dict):
        raise RuntimeError(f"{RELEASE_CONTENTS_NAME} must be a JSON object")
    return metadata


def count_list(value: Any) -> int:
    return len(value) if isinstance(value, list) else 0


def release_metadata_summary(metadata: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": str(metadata.get("schema_version", "")),
        "package_name": str(metadata.get("package_name", "")),
        "version": str(metadata.get("version", "")),
        "git_commit": str(metadata.get("git_commit", "")),
        "generated_at": str(metadata.get("generated_at", "")),
        "file_count": metadata.get("file_count") if isinstance(metadata.get("file_count"), int) else None,
        "file_hash_count": count_list(metadata.get("files")),
        "platform_evidence_included": metadata.get("platform_evidence_included") is True,
        "platform_evidence_file_count": count_list(metadata.get("platform_evidence_files")),
        "remote_smoke_included": metadata.get("remote_smoke_included") is True,
        "remote_smoke_file": str(metadata.get("remote_smoke_file", "")),
        "remote_smoke_sha256": str(metadata.get("remote_smoke_sha256", "")),
    }


def evidence_json_path(path: Path) -> Path:
    return path / EVIDENCE_JSON_NAME if path.is_dir() else path


def metadata_hash_by_path(metadata: dict[str, Any]) -> dict[str, str]:
    hashes = metadata.get("platform_evidence_file_hashes")
    if not isinstance(hashes, list):
        return {}
    result: dict[str, str] = {}
    for item in hashes:
        if not isinstance(item, dict):
            continue
        path = str(item.get("path", "")).strip()
        digest = str(item.get("sha256", "")).strip()
        if path and digest:
            result[path] = digest
    return result


def release_evidence_attachment_step(
    release_package: str,
    evidence: Path,
    remote_smoke: Path,
) -> dict[str, Any]:
    errors: list[str] = []
    details: dict[str, Any] = {
        "release_package": release_package,
        "evidence": str(evidence),
        "remote_smoke": str(remote_smoke),
    }
    try:
        metadata = load_release_metadata(release_package)
        evidence_path = evidence_json_path(evidence)
        expected_evidence_sha = file_sha256(evidence_path)
        expected_remote_sha = file_sha256(remote_smoke)
    except Exception as exc:
        return {
            "id": "release_evidence_attachment",
            "label": "release 包平台证据纳入校验",
            "status": "fail",
            "command": "internal release evidence attachment verification",
            "returncode": 1,
            "stdout_tail": "",
            "stderr_tail": f"release evidence attachment error: {exc}",
            "details": details,
        }

    evidence_files = metadata.get("platform_evidence_files")
    if not isinstance(evidence_files, list):
        evidence_files = []
        errors.append("platform_evidence_files must be a list")
    evidence_file_set = {str(path).strip() for path in evidence_files}
    evidence_hashes = metadata_hash_by_path(metadata)
    remote_smoke_sha = str(metadata.get("remote_smoke_sha256", "")).strip()

    if metadata.get("platform_evidence_included") is not True:
        errors.append("platform_evidence_included must be true for final product gate")
    if EVIDENCE_JSON_NAME not in evidence_file_set:
        errors.append(f"platform_evidence_files must include {EVIDENCE_JSON_NAME}")
    if ARCHIVED_REMOTE_SMOKE not in evidence_file_set:
        errors.append(f"platform_evidence_files must include {ARCHIVED_REMOTE_SMOKE}")
    if metadata.get("remote_smoke_included") is not True:
        errors.append("remote_smoke_included must be true for final product gate")
    if str(metadata.get("remote_smoke_file", "")).strip() != REMOTE_SMOKE_FILE_NAME:
        errors.append(f"remote_smoke_file must be {REMOTE_SMOKE_FILE_NAME}")
    if evidence_hashes.get(EVIDENCE_JSON_NAME) != expected_evidence_sha:
        errors.append(f"{EVIDENCE_JSON_NAME} sha256 must match the evidence argument")
    if evidence_hashes.get(ARCHIVED_REMOTE_SMOKE) != expected_remote_sha:
        errors.append(f"{ARCHIVED_REMOTE_SMOKE} sha256 must match the remote smoke argument")
    if remote_smoke_sha != expected_remote_sha:
        errors.append("remote_smoke_sha256 must match the remote smoke argument")

    details.update(
        {
            "platform_evidence_included": metadata.get("platform_evidence_included") is True,
            "platform_evidence_file_count": len(evidence_file_set),
            "required_evidence_files_present": sorted(
                {EVIDENCE_JSON_NAME, ARCHIVED_REMOTE_SMOKE} & evidence_file_set
            ),
            "remote_smoke_included": metadata.get("remote_smoke_included") is True,
            "remote_smoke_file": str(metadata.get("remote_smoke_file", "")),
            "evidence_sha256_match": evidence_hashes.get(EVIDENCE_JSON_NAME) == expected_evidence_sha,
            "archived_remote_smoke_sha256_match": evidence_hashes.get(ARCHIVED_REMOTE_SMOKE) == expected_remote_sha,
            "remote_smoke_sha256_match": remote_smoke_sha == expected_remote_sha,
            "errors": errors,
        }
    )
    return {
        "id": "release_evidence_attachment",
        "label": "release 包平台证据纳入校验",
        "status": "pass" if not errors else "fail",
        "command": "internal release evidence attachment verification",
        "returncode": 0 if not errors else 1,
        "stdout_tail": (
            "Release package includes the final evidence.json and archived remote smoke report."
            if not errors
            else "Release package is missing required final platform evidence attachments."
        ),
        "stderr_tail": "" if not errors else "; ".join(errors),
        "details": details,
    }


def release_commit_alignment_step(
    release_package: str,
    readiness_report: dict[str, Any] | None,
) -> dict[str, Any]:
    expected_commit = ""
    if isinstance(readiness_report, dict):
        git_info = readiness_report.get("git", {})
        if isinstance(git_info, dict):
            expected_commit = str(git_info.get("commit", "")).strip()

    try:
        metadata = load_release_metadata(release_package)
    except Exception as exc:
        return {
            "id": "release_commit_alignment",
            "label": "release 包提交一致性校验",
            "status": "fail",
            "command": "internal release metadata commit alignment",
            "returncode": 1,
            "stdout_tail": "",
            "stderr_tail": f"release metadata error: {exc}",
            "details": {
                "expected_git_commit": expected_commit,
                "release_git_commit": "",
            },
        }

    release_commit = str(metadata.get("git_commit", "")).strip()
    passed = bool(expected_commit) and release_commit == expected_commit
    return {
        "id": "release_commit_alignment",
        "label": "release 包提交一致性校验",
        "status": "pass" if passed else "fail",
        "command": "internal release metadata commit alignment",
        "returncode": 0 if passed else 1,
        "stdout_tail": (
            "Release package git_commit matches final readiness commit."
            if passed
            else "Release package git_commit does not match final readiness commit."
        ),
        "stderr_tail": "" if passed else "release package git_commit mismatch",
        "details": {
            "expected_git_commit": expected_commit,
            "release_git_commit": release_commit,
        },
    }


def policy_sources_step(
    policy_sources: Path,
    policy_sync_output: Path,
    *,
    runner: Runner = subprocess.run,
) -> dict[str, Any]:
    try:
        if policy_sync_output.exists():
            if not policy_sync_output.is_file():
                raise RuntimeError(f"{policy_sync_output} is not a file")
            policy_sync_output.unlink()
    except Exception as exc:
        return {
            "id": "policy_sources",
            "label": "真实政策来源 dry-run 校验",
            "status": "fail",
            "command": "prepare policy sync output",
            "returncode": 1,
            "stdout_tail": "",
            "stderr_tail": f"policy sync output cleanup error: {exc}",
        }

    step = run_step(
        "policy_sources",
        "真实政策来源 dry-run 校验",
        [
            sys.executable,
            str(PROJECT_ROOT / "scripts" / "sync_policies.py"),
            "--sources",
            str(policy_sources),
            "--output",
            str(policy_sync_output),
        ],
        runner=runner,
    )
    if step["status"] != "pass":
        return step

    try:
        report = load_json(policy_sync_output)
    except Exception as exc:
        step["status"] = "fail"
        step["returncode"] = 1
        step["stderr_tail"] = (step["stderr_tail"] + f"\npolicy sync report error: {exc}").strip()
        return step

    sources = report.get("sources") if isinstance(report.get("sources"), list) else []
    source_statuses = [
        str(item.get("status", "")).strip()
        for item in sources
        if isinstance(item, dict)
    ]
    overall_status = str(report.get("overall_status", "")).strip()
    step["details"] = {
        "sources_file": str(policy_sources),
        "policy_sync_output": str(policy_sync_output),
        "overall_status": overall_status,
        "source_count": len(sources),
        "source_statuses": source_statuses,
    }
    if overall_status != "ready" or not sources or "template_only" in source_statuses:
        step["status"] = "fail"
        step["returncode"] = 1
        step["stderr_tail"] = (
            step["stderr_tail"]
            + "\npolicy sources must be real docs/policy_sources.json with at least one enabled governed source"
        ).strip()
    return step


def build_overall_status(steps: list[dict[str, Any]], readiness_report: dict[str, Any] | None) -> str:
    if any(step["status"] == "fail" for step in steps):
        return "failed"
    if readiness_report and readiness_report.get("overall_status") != "ready":
        return "failed"
    return "ready"


def gate_report_findings(report: dict[str, Any]) -> list[dict[str, str]]:
    from scripts.verify_final_artifacts import scan_text

    text = json.dumps(report, ensure_ascii=False, indent=2)
    return [
        {"source": finding.source, "message": finding.message}
        for finding in scan_text("final_product_gate_report", text)
    ]


def sanitize_report_strings(value: Any) -> Any:
    if isinstance(value, str):
        return redact_sensitive_text(value)
    if isinstance(value, list):
        return [sanitize_report_strings(item) for item in value]
    if isinstance(value, dict):
        return {key: sanitize_report_strings(item) for key, item in value.items()}
    return value


def scrub_step_debug_fields(report: dict[str, Any]) -> dict[str, Any]:
    scrubbed = sanitize_report_strings(report)
    for step in scrubbed.get("steps", []):
        if isinstance(step, dict):
            for key in ("command", "stdout_tail", "stderr_tail"):
                if key in step:
                    step[key] = "[REDACTED_BY_GATE_REPORT_VERIFICATION]"
    return scrubbed


def gate_report_verification_step(findings: list[dict[str, str]]) -> dict[str, Any]:
    return {
        "id": "gate_report_verification",
        "label": "最终闸门报告泄露扫描",
        "status": "pass" if not findings else "fail",
        "command": "internal gate report scan before writing JSON",
        "returncode": 0 if not findings else 1,
        "stdout_tail": (
            "Gate report verification passed."
            if not findings
            else "Gate report verification failed; debug fields were scrubbed before writing."
        ),
        "stderr_tail": "",
        "details": {"finding_count": len(findings), "findings": findings},
    }


def finalize_report_for_output(
    report: dict[str, Any],
    readiness_report: dict[str, Any] | None,
) -> dict[str, Any]:
    findings = gate_report_findings(report)
    if findings:
        report = scrub_step_debug_fields(report)
    report["steps"].append(gate_report_verification_step(findings))
    report["overall_status"] = build_overall_status(report["steps"], readiness_report)

    remaining_findings = gate_report_findings(report)
    if remaining_findings:
        safe_steps = [gate_report_verification_step(remaining_findings)]
        return {
            "schema_version": report.get("schema_version"),
            "generated_at": report.get("generated_at"),
            "overall_status": "failed",
            "inputs": sanitize_report_strings(report.get("inputs", {})),
            "readiness_overall_status": report.get("readiness_overall_status", ""),
            "release_package": "",
            "release_package_sha256": "",
            "release_metadata": {},
            "steps": safe_steps,
        }
    return report


def run_final_product_gate(
    *,
    evidence: Path = DEFAULT_EVIDENCE,
    remote_smoke: Path = DEFAULT_REMOTE_SMOKE,
    readiness_output: Path = DEFAULT_READINESS_OUTPUT,
    gate_output: Path | None = DEFAULT_GATE_OUTPUT,
    release_output: Path | None = None,
    policy_sources: Path = DEFAULT_POLICY_SOURCES,
    policy_sync_output: Path = DEFAULT_POLICY_SYNC_OUTPUT,
    skip_check: bool = False,
    runner: Runner = subprocess.run,
) -> dict[str, Any]:
    steps: list[dict[str, Any]] = []
    readiness_report: dict[str, Any] | None = None
    release_package = ""
    release_package_sha256 = ""
    release_metadata: dict[str, Any] = {}

    if not skip_check:
        steps.append(
            run_step(
                "quality_gate",
                "本地质量门禁",
                [str(PROJECT_ROOT / "scripts" / "check.sh")],
                runner=runner,
            )
        )

    if not steps or steps[-1]["status"] == "pass":
        readiness_command = [
            sys.executable,
            str(PROJECT_ROOT / "scripts" / "platform_readiness.py"),
            "--evidence",
            str(evidence),
            "--remote-smoke",
            str(remote_smoke),
            "--require-evidence",
            "--require-remote-smoke",
            "--require-clean",
            "--output",
            str(readiness_output),
        ]
        readiness_step = run_step(
            "final_readiness",
            "最终平台产品自检",
            readiness_command,
            runner=runner,
        )
        if readiness_step["status"] == "pass":
            try:
                readiness_report = load_json(readiness_output)
            except Exception as exc:
                readiness_step["status"] = "fail"
                readiness_step["stderr_tail"] = (readiness_step["stderr_tail"] + f"\nreadiness report error: {exc}").strip()
            else:
                readiness_status = readiness_report.get("overall_status")
                readiness_step["details"] = {"overall_status": readiness_status}
                if readiness_status != "ready":
                    readiness_step["status"] = "fail"
                    readiness_step["stderr_tail"] = (
                        readiness_step["stderr_tail"]
                        + f"\nreadiness overall_status must be ready, got {readiness_status}"
                    ).strip()
        steps.append(readiness_step)

    if steps and all(step["status"] == "pass" for step in steps):
        steps.append(
            policy_sources_step(
                policy_sources,
                policy_sync_output,
                runner=runner,
            )
        )

    if steps and all(step["status"] == "pass" for step in steps):
        package_command = [
            sys.executable,
            str(PROJECT_ROOT / "scripts" / "build_release_package.py"),
            "--evidence",
            str(evidence),
            "--remote-smoke",
            str(remote_smoke),
        ]
        if release_output:
            package_command.extend(["--output", str(release_output)])
        package_step = run_step(
            "release_package",
            "白名单 release 包生成",
            package_command,
            runner=runner,
        )
        release_package = parse_release_path(package_step["stdout_tail"])
        if release_package:
            try:
                release_package_sha256 = file_sha256(Path(release_package))
            except Exception as exc:
                package_step["status"] = "fail"
                package_step["stderr_tail"] = (
                    package_step["stderr_tail"] + f"\nrelease package hash error: {exc}"
                ).strip()
                release_package = ""
            else:
                try:
                    release_metadata = release_metadata_summary(load_release_metadata(release_package))
                except Exception as exc:
                    package_step["status"] = "fail"
                    package_step["stderr_tail"] = (
                        package_step["stderr_tail"] + f"\nrelease metadata summary error: {exc}"
                    ).strip()
                    release_package = ""
                    release_package_sha256 = ""
                else:
                    package_step["details"] = {
                        "release_package": release_package,
                        "release_package_sha256": release_package_sha256,
                        "release_metadata": release_metadata,
                    }
        elif package_step["status"] == "pass":
            package_step["status"] = "fail"
            package_step["stderr_tail"] = (
                package_step["stderr_tail"] + "\nrelease package path was not reported"
            ).strip()
        steps.append(package_step)

    if release_package and steps and all(step["status"] == "pass" for step in steps):
        steps.append(release_evidence_attachment_step(release_package, evidence, remote_smoke))

    if release_package and steps and all(step["status"] == "pass" for step in steps):
        steps.append(
            run_step(
                "release_integrity",
                "release 包完整性校验",
                [
                    sys.executable,
                    str(PROJECT_ROOT / "scripts" / "verify_release_package.py"),
                    release_package,
                    "--manifest",
                    str(REPO_ROOT / "docs" / "release_manifest.json"),
                ],
                runner=runner,
            )
        )

    if release_package and steps and all(step["status"] == "pass" for step in steps):
        steps.append(release_commit_alignment_step(release_package, readiness_report))

    if release_package and steps and all(step["status"] == "pass" for step in steps):
        steps.append(
            run_step(
                "artifact_verification",
                "最终交付物 token/secret 泄露扫描",
                [
                    sys.executable,
                    str(PROJECT_ROOT / "scripts" / "verify_final_artifacts.py"),
                    release_package,
                    str(evidence),
                    str(remote_smoke),
                    str(readiness_output),
                ],
                runner=runner,
            )
        )

    report = {
        "schema_version": "zhifutong.final_product_gate.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "overall_status": build_overall_status(steps, readiness_report),
        "inputs": {
            "evidence": str(evidence),
            "remote_smoke": str(remote_smoke),
            "readiness_output": str(readiness_output),
            "release_output": str(release_output) if release_output else "",
            "policy_sources": str(policy_sources),
            "policy_sync_output": str(policy_sync_output),
            "skip_check": skip_check,
        },
        "readiness_overall_status": readiness_report.get("overall_status") if readiness_report else "",
        "release_package": release_package,
        "release_package_sha256": release_package_sha256,
        "release_metadata": release_metadata,
        "steps": steps,
    }
    report = finalize_report_for_output(report, readiness_report)
    if gate_output:
        gate_output.parent.mkdir(parents=True, exist_ok=True)
        gate_output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the final Zhifutong product gate.")
    parser.add_argument("--evidence", type=Path, default=DEFAULT_EVIDENCE)
    parser.add_argument("--remote-smoke", type=Path, default=DEFAULT_REMOTE_SMOKE)
    parser.add_argument("--readiness-output", type=Path, default=DEFAULT_READINESS_OUTPUT)
    parser.add_argument("--gate-output", type=Path, default=DEFAULT_GATE_OUTPUT)
    parser.add_argument("--release-output", type=Path, default=None)
    parser.add_argument("--policy-sources", type=Path, default=DEFAULT_POLICY_SOURCES)
    parser.add_argument("--policy-sync-output", type=Path, default=DEFAULT_POLICY_SYNC_OUTPUT)
    parser.add_argument("--skip-check", action="store_true", help="Skip ./scripts/check.sh when it has already passed.")
    args = parser.parse_args()

    report = run_final_product_gate(
        evidence=args.evidence,
        remote_smoke=args.remote_smoke,
        readiness_output=args.readiness_output,
        gate_output=args.gate_output,
        release_output=args.release_output,
        policy_sources=args.policy_sources,
        policy_sync_output=args.policy_sync_output,
        skip_check=args.skip_check,
    )

    print(f"Final product gate: {report['overall_status']}")
    for step in report["steps"]:
        print(f"- {step['id']}: {step['status']}")
    if report["release_package"]:
        print(f"Release package: {report['release_package']}")
    if report.get("release_package_sha256"):
        print(f"Release package sha256: {report['release_package_sha256']}")
    if args.gate_output:
        print(f"Gate report written: {args.gate_output}")
    return 0 if report["overall_status"] == "ready" else 1


if __name__ == "__main__":
    raise SystemExit(main())
