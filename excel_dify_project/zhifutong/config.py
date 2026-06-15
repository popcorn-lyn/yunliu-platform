"""Runtime configuration for the Zhifutong service."""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Tuple


def _int_env(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError:
        return default


def _bool_env(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _csv_env(name: str, default: str) -> Tuple[str, ...]:
    value = os.getenv(name, default)
    return tuple(item.strip() for item in value.split(",") if item.strip())


@dataclass(frozen=True)
class Settings:
    base_dir: Path = Path(__file__).resolve().parent.parent
    app_name: str = "智服通学生服务中心智能办公系统"
    app_version: str = "3.1.0"
    max_upload_size_mb: int = _int_env("ZHIFUTONG_MAX_UPLOAD_MB", 20)
    debug_errors: bool = _bool_env("ZHIFUTONG_DEBUG_ERRORS")
    allow_historical_outputs: bool = _bool_env("ZHIFUTONG_ALLOW_HISTORICAL_OUTPUTS")
    api_token: str = os.getenv("ZHIFUTONG_API_TOKEN", "").strip()
    default_role: str = os.getenv("ZHIFUTONG_DEFAULT_ROLE", "employment_admin").strip()
    output_ttl_hours: int = _int_env("ZHIFUTONG_OUTPUT_TTL_HOURS", 24)
    export_raw_detail: bool = _bool_env("ZHIFUTONG_EXPORT_RAW_DETAIL")
    audit_log_enabled: bool = _bool_env("ZHIFUTONG_AUDIT_LOG_ENABLED", True)
    audit_log_path: str = os.getenv("ZHIFUTONG_AUDIT_LOG_PATH", "logs/audit.log").strip()
    audit_retention_days: int = _int_env("ZHIFUTONG_AUDIT_RETENTION_DAYS", 30)
    allowed_origins: Tuple[str, ...] = _csv_env(
        "ZHIFUTONG_ALLOWED_ORIGINS",
        "http://127.0.0.1:8010,http://localhost:8010",
    )

    @property
    def output_dir(self) -> Path:
        return self.base_dir / "outputs"

    @property
    def audit_log_file(self) -> Path:
        path = Path(self.audit_log_path)
        if path.is_absolute():
            return path
        return self.base_dir / path

    @property
    def static_dir(self) -> Path:
        return self.base_dir / "static"

    @property
    def frontend_dist(self) -> Path:
        return self.base_dir / "frontend" / "dist"

    @property
    def sample_data_dir(self) -> Path:
        return self.base_dir / "sample_data"

    @property
    def brief_dir(self) -> Path:
        return self.base_dir / "简报"

    @property
    def consult_dir(self) -> Path:
        return self.base_dir / "咨询"

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def api_auth_enabled(self) -> bool:
        return bool(self.api_token)


settings = Settings()
settings.output_dir.mkdir(parents=True, exist_ok=True)
