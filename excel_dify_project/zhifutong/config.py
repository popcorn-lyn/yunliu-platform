"""Runtime configuration for the Zhifutong service."""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Tuple

try:  # 启动时加载本地 .env（override=False：不覆盖已存在的真实环境变量）。
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=False)
except Exception:  # python-dotenv 缺失或读取失败时静默跳过，保持纯环境变量运行。
    pass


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
    trust_proxy_headers: bool = _bool_env("ZHIFUTONG_TRUST_PROXY_HEADERS")
    identity_context_secret: str = os.getenv("ZHIFUTONG_IDENTITY_CONTEXT_SECRET", "").strip()
    output_ttl_hours: int = _int_env("ZHIFUTONG_OUTPUT_TTL_HOURS", 24)
    export_raw_detail: bool = _bool_env("ZHIFUTONG_EXPORT_RAW_DETAIL")
    audit_log_enabled: bool = _bool_env("ZHIFUTONG_AUDIT_LOG_ENABLED", True)
    audit_log_path: str = os.getenv("ZHIFUTONG_AUDIT_LOG_PATH", "logs/audit.log").strip()
    audit_retention_days: int = _int_env("ZHIFUTONG_AUDIT_RETENTION_DAYS", 30)
    allowed_origins: Tuple[str, ...] = _csv_env(
        "ZHIFUTONG_ALLOWED_ORIGINS",
        "http://127.0.0.1:8010,http://localhost:8010",
    )

    # 大模型（DeepSeek，OpenAI 兼容接口）。未配置或异常时一律降级到确定性逻辑。
    llm_enabled: bool = _bool_env("ZHIFUTONG_LLM_ENABLED")
    llm_api_key: str = os.getenv("ZHIFUTONG_LLM_API_KEY", "").strip()
    llm_base_url: str = os.getenv("ZHIFUTONG_LLM_BASE_URL", "https://api.deepseek.com").strip()
    llm_model: str = os.getenv("ZHIFUTONG_LLM_MODEL", "deepseek-chat").strip()
    llm_timeout_sec: int = _int_env("ZHIFUTONG_LLM_TIMEOUT_SEC", 30)

    # 可插拔 Embedding。无 key 或 RAG 未开启时回退关键词检索。
    # provider 选择：auto=有 key 用 OpenAI 兼容，否则用本地 fastembed；local/openai 为强制指定。
    rag_enabled: bool = _bool_env("ZHIFUTONG_RAG_ENABLED")
    embed_provider: str = os.getenv("ZHIFUTONG_EMBED_PROVIDER", "auto").strip().lower()
    embed_api_key: str = os.getenv("ZHIFUTONG_EMBED_API_KEY", "").strip()
    embed_base_url: str = os.getenv(
        "ZHIFUTONG_EMBED_BASE_URL",
        "https://dashscope.aliyuncs.com/compatible-mode/v1",
    ).strip()
    embed_model: str = os.getenv("ZHIFUTONG_EMBED_MODEL", "text-embedding-v3").strip()
    # 本地嵌入模型（fastembed，onnx，无需 key，本地运行）。
    local_embed_model: str = os.getenv(
        "ZHIFUTONG_LOCAL_EMBED_MODEL", "BAAI/bge-small-zh-v1.5"
    ).strip()
    embed_timeout_sec: int = _int_env("ZHIFUTONG_EMBED_TIMEOUT_SEC", 30)

    @property
    def llm_ready(self) -> bool:
        return bool(self.llm_enabled and self.llm_api_key and self.llm_base_url and self.llm_model)

    @property
    def openai_embed_ready(self) -> bool:
        """OpenAI 兼容向量服务配置是否齐全（key+base_url+model）。"""

        return bool(self.embed_api_key and self.embed_base_url and self.embed_model)

    @property
    def local_embed_ready(self) -> bool:
        """本地 fastembed 是否可用：包已安装且配置了本地模型名。

        只检测可导入性，不实际加载模型（不触网、不下载），保证启动与测试安全。
        """

        if not self.local_embed_model:
            return False
        try:  # pragma: no cover - 取决于运行环境是否安装 fastembed
            import importlib.util

            return importlib.util.find_spec("fastembed") is not None
        except Exception:
            return False

    @property
    def rag_ready(self) -> bool:
        """RAG 就绪：开启 RAG 且至少有一种可用嵌入（OpenAI 兼容 key 或本地 fastembed）。

        provider=openai 时只认 OpenAI 兼容配置；provider=local 时只认本地 fastembed；
        provider=auto 时两者有其一即可。
        """

        if not self.rag_enabled:
            return False
        if self.embed_provider == "openai":
            return self.openai_embed_ready
        if self.embed_provider == "local":
            return self.local_embed_ready
        return self.openai_embed_ready or self.local_embed_ready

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
    def data_dir(self) -> Path:
        """运行期缓存目录（向量索引等），不入库（见 .gitignore）。"""

        return self.base_dir / "data"

    @property
    def consult_vector_cache(self) -> Path:
        return self.data_dir / "consult_vectors.npz"

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def api_auth_enabled(self) -> bool:
        return bool(self.api_token)


settings = Settings()
settings.output_dir.mkdir(parents=True, exist_ok=True)
