"""Runtime configuration for the Zhifutong service."""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Tuple


def _csv_env(name: str, default: str) -> Tuple[str, ...]:
    value = os.getenv(name, default)
    return tuple(item.strip() for item in value.split(",") if item.strip())


@dataclass(frozen=True)
class Settings:
    base_dir: Path = Path(__file__).resolve().parent.parent
    app_name: str = "智服通学生服务中心智能办公系统"
    app_version: str = "3.1.0"
    max_upload_size_mb: int = int(os.getenv("ZHIFUTONG_MAX_UPLOAD_MB", "20"))
    debug_errors: bool = os.getenv("ZHIFUTONG_DEBUG_ERRORS", "0") == "1"
    allow_historical_outputs: bool = os.getenv("ZHIFUTONG_ALLOW_HISTORICAL_OUTPUTS", "0") == "1"
    allowed_origins: Tuple[str, ...] = _csv_env(
        "ZHIFUTONG_ALLOWED_ORIGINS",
        "http://127.0.0.1:8010,http://localhost:8010",
    )

    @property
    def output_dir(self) -> Path:
        return self.base_dir / "outputs"

    @property
    def brief_dir(self) -> Path:
        return self.base_dir / "简报"

    @property
    def consult_dir(self) -> Path:
        return self.base_dir / "咨询"

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024


settings = Settings()
settings.output_dir.mkdir(parents=True, exist_ok=True)
