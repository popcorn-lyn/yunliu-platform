#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_DIR="$(cd "$PROJECT_DIR/.." && pwd)"
PYTHONPYCACHEPREFIX="${PYTHONPYCACHEPREFIX:-/tmp/zhifutong_pycache}"
CHECK_RELEASE_PACKAGE="${CHECK_RELEASE_PACKAGE:-/tmp/zhifutong_check_release.zip}"

if [[ -z "${PYTHON_BIN:-}" ]]; then
  if [[ -x "$PROJECT_DIR/.venv/bin/python" ]]; then
    PYTHON_BIN="$PROJECT_DIR/.venv/bin/python"
  elif command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="python3"
  else
    PYTHON_BIN="python"
  fi
fi

cd "$PROJECT_DIR"

"$PYTHON_BIN" -m pytest
"$PYTHON_BIN" scripts/preflight_release.py
env PYTHONPYCACHEPREFIX="$PYTHONPYCACHEPREFIX" "$PYTHON_BIN" -m compileall main.py mainback.py zhifutong
"$PYTHON_BIN" scripts/validate_training_alignment.py
"$PYTHON_BIN" scripts/validate_product_acceptance_matrix.py
"$PYTHON_BIN" scripts/validate_env_template.py
"$PYTHON_BIN" scripts/validate_frontend_dist.py
"$PYTHON_BIN" scripts/validate_platform_setup.py
"$PYTHON_BIN" scripts/validate_platform_contract.py
"$PYTHON_BIN" scripts/validate_identity_gateway_contract.py
"$PYTHON_BIN" scripts/validate_knowledge_base_manifest.py
"$PYTHON_BIN" scripts/validate_dify_workflow_blueprint.py
"$PYTHON_BIN" scripts/validate_dependency_pins.py
"$PYTHON_BIN" scripts/validate_policy_sources.py
"$PYTHON_BIN" scripts/sync_policies.py --output /tmp/zhifutong_policy_sync_plan.json
"$PYTHON_BIN" scripts/audit_deployment_config.py --profile local --output /tmp/zhifutong_deployment_config_audit.json
"$PYTHON_BIN" scripts/export_audit_report.py --output /tmp/zhifutong_audit_report.md --json-output /tmp/zhifutong_audit_report.json
"$PYTHON_BIN" scripts/prepare_platform_operator_pack.py --output-dir /tmp/zhifutong_platform_operator_pack --force
"$PYTHON_BIN" scripts/validate_platform_operator_pack.py /tmp/zhifutong_platform_operator_pack
"$PYTHON_BIN" scripts/platform_readiness.py --output /tmp/zhifutong_platform_readiness.json --action-plan-output /tmp/zhifutong_platform_readiness_actions.md
"$PYTHON_BIN" scripts/build_release_package.py --allow-dirty --output "$CHECK_RELEASE_PACKAGE"
"$PYTHON_BIN" scripts/verify_release_package.py "$CHECK_RELEASE_PACKAGE" --manifest "$REPO_DIR/docs/release_manifest.json"
"$PYTHON_BIN" scripts/verify_final_artifacts.py "$CHECK_RELEASE_PACKAGE"
node --check static/app.js
bash -n start.sh
"$PYTHON_BIN" -m json.tool "$REPO_DIR/docs/dify/workflow_blueprint.json" >/tmp/workflow_blueprint.pretty.json
