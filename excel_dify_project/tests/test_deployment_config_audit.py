import importlib.util
import json
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "audit_deployment_config.py"
TOKEN_ENV_KEY = "ZHIFUTONG_API_" + "TOKEN"
TOKEN_VALUE = "public-demo-secret-token-" + "123456"
IDENTITY_SECRET_ENV_KEY = "ZHIFUTONG_IDENTITY_CONTEXT_SECRET"
IDENTITY_SECRET_VALUE = "identity-context-secret-for-public-demo-123456"


def load_audit_module():
    spec = importlib.util.spec_from_file_location("audit_deployment_config", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def write_env(tmp_path: Path, content: str) -> Path:
    env_file = tmp_path / ".env.audit"
    env_file.write_text(content, encoding="utf-8")
    return env_file


def token_env_line() -> str:
    return TOKEN_ENV_KEY + "=" + TOKEN_VALUE


def identity_secret_env_line() -> str:
    return IDENTITY_SECRET_ENV_KEY + "=" + IDENTITY_SECRET_VALUE


def check_by_id(report: dict, check_id: str) -> dict:
    return {check["check_id"]: check for check in report["checks"]}[check_id]


def test_deployment_config_audit_allows_local_demo_without_token(tmp_path):
    audit = load_audit_module()
    env_file = write_env(
        tmp_path,
        "\n".join(
            [
                "ZHIFUTONG_ALLOWED_ORIGINS=http://127.0.0.1:8010,http://localhost:8010",
                "ZHIFUTONG_DEBUG_ERRORS=0",
                "ZHIFUTONG_EXPORT_RAW_DETAIL=0",
                "ZHIFUTONG_ALLOW_HISTORICAL_OUTPUTS=0",
                "ZHIFUTONG_AUDIT_LOG_ENABLED=1",
            ]
        ),
    )

    report = audit.build_audit_report(profile="local", env_file=env_file)

    assert report["overall_status"] == "ready_with_warnings"
    assert check_by_id(report, "api_token")["status"] == "warn"
    assert check_by_id(report, "allowed_origins")["status"] == "pass"


def test_deployment_config_audit_accepts_safe_public_profile(tmp_path):
    audit = load_audit_module()
    env_file = write_env(
        tmp_path,
        "\n".join(
            [
                token_env_line(),
                identity_secret_env_line(),
                "ZHIFUTONG_ALLOWED_ORIGINS=https://demo.example.edu",
                "ZHIFUTONG_DEBUG_ERRORS=0",
                "ZHIFUTONG_EXPORT_RAW_DETAIL=0",
                "ZHIFUTONG_ALLOW_HISTORICAL_OUTPUTS=0",
                "ZHIFUTONG_DEFAULT_ROLE=employment_admin",
                "ZHIFUTONG_TRUST_PROXY_HEADERS=0",
                "ZHIFUTONG_AUDIT_LOG_ENABLED=1",
                "ZHIFUTONG_AUDIT_RETENTION_DAYS=30",
                "ZHIFUTONG_MAX_UPLOAD_MB=20",
                "ZHIFUTONG_OUTPUT_TTL_HOURS=24",
            ]
        ),
    )

    report = audit.build_audit_report(profile="public", env_file=env_file)

    assert report["overall_status"] == "ready"
    assert check_by_id(report, "api_token")["details"]["configured"] is True
    assert check_by_id(report, "identity_context_secret")["details"]["configured"] is True
    assert TOKEN_VALUE not in json.dumps(report, ensure_ascii=False)
    assert IDENTITY_SECRET_VALUE not in json.dumps(report, ensure_ascii=False)


def test_deployment_config_audit_accepts_safe_platform_profile(tmp_path):
    audit = load_audit_module()
    env_file = write_env(
        tmp_path,
        "\n".join(
            [
                token_env_line(),
                identity_secret_env_line(),
                "ZHIFUTONG_ALLOWED_ORIGINS=https://chat.dlut.edu.cn",
                "ZHIFUTONG_DEBUG_ERRORS=0",
                "ZHIFUTONG_EXPORT_RAW_DETAIL=0",
                "ZHIFUTONG_ALLOW_HISTORICAL_OUTPUTS=0",
                "ZHIFUTONG_DEFAULT_ROLE=employment_admin",
                "ZHIFUTONG_TRUST_PROXY_HEADERS=0",
                "ZHIFUTONG_AUDIT_LOG_ENABLED=1",
                "ZHIFUTONG_AUDIT_RETENTION_DAYS=30",
                "ZHIFUTONG_MAX_UPLOAD_MB=20",
                "ZHIFUTONG_OUTPUT_TTL_HOURS=24",
            ]
        ),
    )

    report = audit.build_audit_report(profile="platform", env_file=env_file)

    assert report["overall_status"] == "ready"
    assert check_by_id(report, "allowed_origins")["details"]["origins"] == ["https://chat.dlut.edu.cn"]


def test_deployment_config_audit_rejects_public_profile_without_token(tmp_path):
    audit = load_audit_module()
    env_file = write_env(tmp_path, "ZHIFUTONG_ALLOWED_ORIGINS=https://demo.example.edu\n")

    report = audit.build_audit_report(profile="public", env_file=env_file)

    assert report["overall_status"] == "failed"
    assert check_by_id(report, "api_token")["status"] == "fail"
    assert check_by_id(report, "identity_context_secret")["status"] == "fail"


def test_deployment_config_audit_rejects_public_wildcard_and_debug(tmp_path):
    audit = load_audit_module()
    env_file = write_env(
        tmp_path,
        "\n".join(
            [
                token_env_line(),
                identity_secret_env_line(),
                "ZHIFUTONG_ALLOWED_ORIGINS=*",
                "ZHIFUTONG_DEBUG_ERRORS=1",
                "ZHIFUTONG_EXPORT_RAW_DETAIL=1",
                "ZHIFUTONG_ALLOW_HISTORICAL_OUTPUTS=1",
            ]
        ),
    )

    report = audit.build_audit_report(profile="public", env_file=env_file)

    assert report["overall_status"] == "failed"
    assert check_by_id(report, "allowed_origins")["status"] == "fail"
    assert check_by_id(report, "zhifutong_debug_errors")["status"] == "fail"
    assert check_by_id(report, "zhifutong_export_raw_detail")["status"] == "fail"
    assert check_by_id(report, "zhifutong_allow_historical_outputs")["status"] == "fail"


def test_deployment_config_audit_rejects_public_localhost_origins(tmp_path):
    audit = load_audit_module()
    env_file = write_env(
        tmp_path,
        "\n".join(
            [
                token_env_line(),
                identity_secret_env_line(),
                "ZHIFUTONG_ALLOWED_ORIGINS=http://127.0.0.1:8010,http://localhost:8010",
                "ZHIFUTONG_DEBUG_ERRORS=0",
                "ZHIFUTONG_EXPORT_RAW_DETAIL=0",
                "ZHIFUTONG_ALLOW_HISTORICAL_OUTPUTS=0",
            ]
        ),
    )

    report = audit.build_audit_report(profile="public", env_file=env_file)

    assert report["overall_status"] == "failed"
    allowed_origins = check_by_id(report, "allowed_origins")
    assert allowed_origins["status"] == "fail"
    assert allowed_origins["details"]["reason"] == "localhost_not_allowed_for_public_profile"


def test_deployment_config_audit_rejects_platform_profile_without_chat_origin(tmp_path):
    audit = load_audit_module()
    env_file = write_env(
        tmp_path,
        "\n".join(
            [
                token_env_line(),
                identity_secret_env_line(),
                "ZHIFUTONG_ALLOWED_ORIGINS=https://demo.example.edu",
                "ZHIFUTONG_DEBUG_ERRORS=0",
                "ZHIFUTONG_EXPORT_RAW_DETAIL=0",
                "ZHIFUTONG_ALLOW_HISTORICAL_OUTPUTS=0",
            ]
        ),
    )

    report = audit.build_audit_report(profile="platform", env_file=env_file)
    allowed_origins = check_by_id(report, "allowed_origins")

    assert report["overall_status"] == "failed"
    assert allowed_origins["status"] == "fail"
    assert allowed_origins["details"]["reason"] == "platform_origin_missing"
    assert allowed_origins["details"]["required_origin"] == "https://chat.dlut.edu.cn"


def test_deployment_config_audit_rejects_origins_with_path_query_or_credentials(tmp_path):
    audit = load_audit_module()
    env_file = write_env(
        tmp_path,
        "\n".join(
            [
                token_env_line(),
                identity_secret_env_line(),
                "ZHIFUTONG_ALLOWED_ORIGINS=https://chat.dlut.edu.cn/app,https://user:secret@chat.dlut.edu.cn,https://chat.dlut.edu.cn?token=secret",
                "ZHIFUTONG_DEBUG_ERRORS=0",
                "ZHIFUTONG_EXPORT_RAW_DETAIL=0",
                "ZHIFUTONG_ALLOW_HISTORICAL_OUTPUTS=0",
            ]
        ),
    )

    report = audit.build_audit_report(profile="platform", env_file=env_file)
    allowed_origins = check_by_id(report, "allowed_origins")

    assert report["overall_status"] == "failed"
    assert allowed_origins["status"] == "fail"
    assert allowed_origins["details"]["reason"] == "origin_must_be_scheme_host_port_only"
    assert len(allowed_origins["details"]["invalid_origins"]) == 3


def test_deployment_config_audit_cli_writes_json_report(tmp_path):
    env_file = write_env(
        tmp_path,
        "\n".join(
            [
                token_env_line(),
                identity_secret_env_line(),
                "ZHIFUTONG_ALLOWED_ORIGINS=https://demo.example.edu",
                "ZHIFUTONG_DEBUG_ERRORS=0",
                "ZHIFUTONG_EXPORT_RAW_DETAIL=0",
                "ZHIFUTONG_ALLOW_HISTORICAL_OUTPUTS=0",
            ]
        ),
    )
    output_path = tmp_path / "audit.json"

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_PATH),
            "--profile",
            "public",
            "--env-file",
            str(env_file),
            "--output",
            str(output_path),
        ],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Deployment config audit written" in result.stdout
    report = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["schema_version"] == "zhifutong.deployment_config_audit.v1"
    assert report["overall_status"] == "ready"
