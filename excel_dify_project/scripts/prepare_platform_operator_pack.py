#!/usr/bin/env python3
"""Prepare a platform operator pack for configuring Zhifutong on DLUT Agent Platform."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
DEFAULT_OUTPUT_DIR = Path("/tmp/zhifutong_platform_operator_pack")
DEFAULT_EVIDENCE = REPO_ROOT / "platform_evidence" / "evidence.json"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.audit_deployment_config import build_audit_report, write_report as write_audit_report  # noqa: E402
from scripts.export_platform_setup_bundle import export_platform_setup_bundle  # noqa: E402
from scripts.platform_evidence_report import build_gap_report, write_report as write_evidence_report  # noqa: E402
from scripts.validate_training_alignment import validate_training_alignment  # noqa: E402


CORE_DOCS = [
    "docs/PLATFORM_AGENT_BUILD_GUIDE.md",
    "docs/PLATFORM_CONFIGURATION_CHECKLIST.md",
    "docs/PLATFORM_SETUP_PACKAGE.md",
    "docs/PLATFORM_ACCEPTANCE_EVIDENCE.md",
    "docs/PLATFORM_READINESS.md",
    "docs/PLATFORM_REMOTE_SMOKE.md",
    "docs/PLATFORM_TRAINING_ALIGNMENT.md",
    "docs/PRODUCT_ACCEPTANCE_MATRIX.md",
    "docs/PLATFORM_PLUGIN_SPEC.md",
    "docs/FINAL_DELIVERY_CHECKLIST.md",
    "docs/FINAL_PRODUCT_GATE.md",
    "docs/DEMO_SCRIPT.md",
    "docs/DEFENSE_SCRIPT.md",
    "docs/DEPLOYMENT.md",
    "docs/SECURITY_BASELINE.md",
]

PLATFORM_FILES = [
    "docs/platform/app_config.json",
    "docs/platform/plugin_manifest.json",
    "docs/platform/openapi.json",
    "docs/platform/evidence_template.json",
    "docs/platform/training_alignment.json",
    "docs/platform/product_acceptance_matrix.json",
    "docs/platform/code_blocks/extract_employment_summary.php",
    "docs/platform/code_blocks/normalize_notice_metadata.php",
    "docs/platform/code_blocks/decide_consult_handoff.php",
]


def git_short_sha() -> str:
    result = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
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


def ensure_output_dir(output_dir: Path, *, force: bool) -> None:
    resolved = output_dir.expanduser().resolve()
    forbidden = {REPO_ROOT.resolve(), PROJECT_ROOT.resolve(), Path.home().resolve()}
    if resolved in forbidden:
        raise RuntimeError(f"refusing to use unsafe output directory: {resolved}")
    if output_dir.exists():
        if not force:
            raise FileExistsError(f"{output_dir} already exists; use --force to overwrite")
        if output_dir.is_file():
            output_dir.unlink()
        else:
            shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)


def copy_repo_file(relative_path: str, output_dir: Path) -> Path:
    source = REPO_ROOT / relative_path
    if not source.is_file():
        raise FileNotFoundError(f"operator pack source missing: {relative_path}")
    target = output_dir / relative_path
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
    return target


def relative_to_output(path: Path, output_dir: Path) -> str:
    return str(path.relative_to(output_dir))


def status_summary(evidence_report: dict[str, Any], deployment_report: dict[str, Any], training_errors: list[str]) -> str:
    if training_errors or deployment_report["overall_status"] == "failed":
        return "blocked"
    if evidence_report["overall_status"] == "ready" and deployment_report["overall_status"] == "ready":
        return "ready_for_platform_operator_review"
    return "operator_action_required"


def render_readme(
    *,
    generated_at: str,
    commit: str,
    output_dir: Path,
    generated_files: dict[str, str],
    copied_files: list[str],
    evidence_report: dict[str, Any],
    deployment_report: dict[str, Any],
    training_errors: list[str],
) -> str:
    overall_status = status_summary(evidence_report, deployment_report, training_errors)
    return "\n".join(
        [
            "# 智服通平台配置操作包",
            "",
            f"- 生成时间：`{generated_at}`",
            f"- 仓库提交：`{commit}`",
            f"- 操作包目录：`{output_dir}`",
            f"- 总体状态：`{overall_status}`",
            "",
            "本操作包用于在大工智能体平台配置“智服通学生服务中心智能体”。它不包含真实平台截图，不替代远程冒烟和平台证据校验。",
            "",
            "## 1. 先复制平台配置",
            "",
            f"- 单页复制包：`{generated_files['setup_bundle']}`",
            "- 平台配置人员可从该文件复制智能体名称、描述、开场白、系统提示词、推荐问题、知识库参数、插件字段、工作流路由和 PHP 代码块。",
            "",
            "## 2. 再补真实平台证据",
            "",
            f"- 证据缺口报告：`{generated_files['evidence_gap_report']}`",
            f"- 当前证据状态：`{evidence_report['overall_status']}`",
            "- 在真实平台完成截图后，填写 `platform_evidence/evidence.json`，再运行 `validate_platform_evidence.py`。",
            "",
            "## 3. 部署前检查环境变量",
            "",
            f"- 部署配置审计：`{generated_files['deployment_config_audit']}`",
            f"- 当前部署配置状态：`{deployment_report['overall_status']}`",
            "- 公开演示或部署前请使用 `--profile public --env-file .env` 重新生成审计报告。",
            "",
            "## 4. 培训要求对齐",
            "",
            f"- 培训对齐状态：`{'pass' if not training_errors else 'fail'}`",
            "- 培训材料要求与仓库证据的映射见 `docs/PLATFORM_TRAINING_ALIGNMENT.md` 和 `docs/platform/training_alignment.json`。",
            "- 产品验收矩阵见 `docs/PRODUCT_ACCEPTANCE_MATRIX.md` 和 `docs/platform/product_acceptance_matrix.json`，用于把平台截图和端到端用例映射到业务任务。",
            "",
            "## 5. 完成后运行",
            "",
            "```bash",
            "cd excel_dify_project",
            "./scripts/remote_platform_smoke.py --base-url https://your-demo-domain.example --token \"$ZHIFUTONG_API_TOKEN\" --output /tmp/zhifutong_remote_smoke.json",
            "./scripts/record_remote_smoke_evidence.py --evidence ../platform_evidence/evidence.json --remote-smoke /tmp/zhifutong_remote_smoke.json --force",
            "./scripts/platform_evidence_report.py --evidence ../platform_evidence/evidence.json --output /tmp/zhifutong_platform_evidence_gap_report.md --fail-on-incomplete",
            "./scripts/platform_readiness.py --evidence ../platform_evidence/evidence.json --remote-smoke ../platform_evidence/reports/remote_smoke.json --require-evidence --require-remote-smoke --require-clean --output /tmp/zhifutong_platform_readiness_final.json",
            "./scripts/final_product_gate.py --evidence ../platform_evidence/evidence.json --remote-smoke ../platform_evidence/reports/remote_smoke.json --gate-output /tmp/zhifutong_final_product_gate.json",
            "```",
            "",
            "## 6. 随包文件",
            "",
            *[f"- `{path}`" for path in sorted(copied_files)],
            "",
        ]
    )


def write_manifest(
    *,
    output_dir: Path,
    generated_at: str,
    commit: str,
    generated_files: dict[str, str],
    copied_files: list[str],
    evidence_report: dict[str, Any],
    deployment_report: dict[str, Any],
    training_errors: list[str],
) -> Path:
    hash_paths = sorted(set([*generated_files.values(), *copied_files]) - {"OPERATOR_PACK_MANIFEST.json"})
    manifest = {
        "schema_version": "zhifutong.platform_operator_pack.v1",
        "generated_at": generated_at,
        "git_commit": commit,
        "overall_status": status_summary(evidence_report, deployment_report, training_errors),
        "generated_files": generated_files,
        "copied_files": sorted(copied_files),
        "evidence_gap_status": evidence_report["overall_status"],
        "deployment_config_status": deployment_report["overall_status"],
        "training_alignment_status": "pass" if not training_errors else "fail",
        "training_alignment_errors": training_errors,
        "does_not_include_real_platform_screenshots": True,
        "file_hashes": [
            {
                "path": relative_path,
                "sha256": file_sha256(output_dir / relative_path),
            }
            for relative_path in hash_paths
        ],
    }
    manifest_path = output_dir / "OPERATOR_PACK_MANIFEST.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest_path


def prepare_operator_pack(
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    *,
    evidence: Path = DEFAULT_EVIDENCE,
    deployment_profile: str = "local",
    env_file: Path | None = None,
    force: bool = False,
) -> dict[str, Any]:
    ensure_output_dir(output_dir, force=force)
    generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    commit = git_short_sha()

    setup_bundle_path = output_dir / "generated" / "platform_setup_bundle.md"
    export_platform_setup_bundle(output_path=setup_bundle_path)

    evidence_report = build_gap_report(evidence)
    evidence_report_path = output_dir / "generated" / "platform_evidence_gap_report.md"
    write_evidence_report(evidence_report, evidence_report_path)

    deployment_report = build_audit_report(profile=deployment_profile, env_file=env_file)
    deployment_report_path = output_dir / "generated" / "deployment_config_audit.json"
    write_audit_report(deployment_report, deployment_report_path)

    training_errors = validate_training_alignment()

    copied_files: list[str] = []
    for relative_path in [*CORE_DOCS, *PLATFORM_FILES]:
        target = copy_repo_file(relative_path, output_dir)
        copied_files.append(relative_to_output(target, output_dir))

    generated_files = {
        "setup_bundle": relative_to_output(setup_bundle_path, output_dir),
        "evidence_gap_report": relative_to_output(evidence_report_path, output_dir),
        "deployment_config_audit": relative_to_output(deployment_report_path, output_dir),
    }
    readme_path = output_dir / "README.md"
    readme_path.write_text(
        render_readme(
            generated_at=generated_at,
            commit=commit,
            output_dir=output_dir,
            generated_files=generated_files,
            copied_files=copied_files,
            evidence_report=evidence_report,
            deployment_report=deployment_report,
            training_errors=training_errors,
        ),
        encoding="utf-8",
    )
    generated_files["readme"] = relative_to_output(readme_path, output_dir)
    generated_files["manifest"] = "OPERATOR_PACK_MANIFEST.json"
    manifest_path = write_manifest(
        output_dir=output_dir,
        generated_at=generated_at,
        commit=commit,
        generated_files=generated_files,
        copied_files=copied_files,
        evidence_report=evidence_report,
        deployment_report=deployment_report,
        training_errors=training_errors,
    )

    return {
        "output_dir": str(output_dir),
        "manifest": str(manifest_path),
        "overall_status": status_summary(evidence_report, deployment_report, training_errors),
        "generated_files": generated_files,
        "copied_file_count": len(copied_files),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare a Zhifutong platform operator pack.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--evidence", type=Path, default=DEFAULT_EVIDENCE)
    parser.add_argument("--deployment-profile", choices=["local", "public", "platform"], default="local")
    parser.add_argument("--env-file", type=Path, default=None)
    parser.add_argument("--force", action="store_true", help="Overwrite an existing output directory.")
    args = parser.parse_args()

    try:
        result = prepare_operator_pack(
            args.output_dir,
            evidence=args.evidence,
            deployment_profile=args.deployment_profile,
            env_file=args.env_file,
            force=args.force,
        )
    except Exception as exc:
        print(f"platform operator pack failed: {exc}", file=sys.stderr)
        return 1

    print(f"Platform operator pack written: {result['output_dir']}")
    print(f"Manifest: {result['manifest']}")
    print(f"Overall status: {result['overall_status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
