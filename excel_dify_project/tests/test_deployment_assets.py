from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent


def read_project_file(name: str) -> str:
    return (PROJECT_ROOT / name).read_text(encoding="utf-8")


def test_dockerfile_uses_non_root_runtime_and_safe_entrypoint():
    dockerfile = read_project_file("Dockerfile")

    assert "FROM python:3.11-slim" in dockerfile
    assert "COPY requirements.txt /app/requirements.txt" in dockerfile
    assert "USER zhifutong" in dockerfile
    assert '"--host", "0.0.0.0"' in dockerfile
    assert '"--port", "8010"' in dockerfile
    assert "ZHIFUTONG_AUDIT_LOG_PATH=logs/audit.log" in dockerfile


def test_dockerignore_excludes_runtime_outputs_and_secrets():
    dockerignore = read_project_file(".dockerignore")

    assert ".env" in dockerignore
    assert "outputs/*" in dockerignore
    assert "!outputs/.gitkeep" in dockerignore
    assert "logs/*" in dockerignore
    assert "!logs/.gitkeep" in dockerignore
    assert "policies/*" in dockerignore
    assert ".venv/" in dockerignore


def test_compose_requires_token_and_keeps_runtime_data_in_named_volumes():
    compose = read_project_file("docker-compose.yml")

    assert "ZHIFUTONG_API_TOKEN: \"${ZHIFUTONG_API_TOKEN:?" in compose
    assert "ZHIFUTONG_IDENTITY_CONTEXT_SECRET: \"${ZHIFUTONG_IDENTITY_CONTEXT_SECRET:?" in compose
    assert "ZHIFUTONG_TRUST_PROXY_HEADERS: \"${ZHIFUTONG_TRUST_PROXY_HEADERS:-0}\"" in compose
    assert "ZHIFUTONG_EXPORT_RAW_DETAIL: \"${ZHIFUTONG_EXPORT_RAW_DETAIL:-0}\"" in compose
    assert "ZHIFUTONG_AUDIT_RETENTION_DAYS: \"${ZHIFUTONG_AUDIT_RETENTION_DAYS:-30}\"" in compose
    assert "zhifutong_outputs:/app/outputs" in compose
    assert "zhifutong_logs:/app/logs" in compose
    assert "urllib.request.urlopen('http://127.0.0.1:8010/readyz'" in compose


def test_start_sh_uses_local_virtualenv_and_loopback_default():
    start_sh = read_project_file("start.sh")

    assert "set -euo pipefail" in start_sh
    assert 'HOST="${HOST:-127.0.0.1}"' in start_sh
    assert 'PYTHON_BIN="${PYTHON_BIN:-.venv/bin/python}"' in start_sh
    assert 'exec "$PYTHON_BIN" -m uvicorn main:app --host "$HOST" --port "$PORT"' in start_sh


def test_deployment_doc_records_public_safety_checks():
    deployment_doc = (REPO_ROOT / "docs" / "DEPLOYMENT.md").read_text(encoding="utf-8")

    assert "公开部署都必须" in deployment_doc
    assert "ZHIFUTONG_API_TOKEN" in deployment_doc
    assert "ZHIFUTONG_IDENTITY_CONTEXT_SECRET" in deployment_doc
    assert "CORS 不使用 `*`" in deployment_doc
    assert "Compose healthcheck 使用 `/readyz`" in deployment_doc
    assert "/healthz" in deployment_doc
    assert "/readyz" in deployment_doc
    assert "/audit/events" in deployment_doc
