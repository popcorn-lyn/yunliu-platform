"""可插拔 Embedding 接口与两种实现。

- ``OpenAICompatibleEmbeddingProvider``：OpenAI 兼容（DashScope / OpenAI），需 key。
- ``LocalEmbeddingProvider``：本地 fastembed（onnx，无需 key、不依赖 torch），懒加载 + 进程内单例。

选择策略（``get_default_embedding_provider()``）：
- RAG 未就绪（``settings.rag_ready`` 为假）→ 返回 ``None``，consult 检索回退关键词。
- ``ZHIFUTONG_EMBED_PROVIDER=openai`` → 仅用 OpenAI 兼容。
- ``=local`` → 仅用本地 fastembed。
- ``=auto``（默认）→ 有 key 用 OpenAI 兼容，否则用本地 fastembed；都不可用返回 ``None``。

任何异常都吞掉返回 ``None``，绝不抛错；嵌入/模型加载严格 gate 在 ``rag_ready`` 之后，
保证默认离线（测试默认 RAG 关闭，不会触发任何模型加载或网络请求）。
"""

import threading
from typing import List, Optional, Sequence

from .config import settings


class EmbeddingProvider:
    """Embedding provider 抽象接口。"""

    name: str = "base"

    def is_available(self) -> bool:  # pragma: no cover - 抽象基类
        raise NotImplementedError

    def embed(self, texts: Sequence[str]) -> Optional[List[List[float]]]:  # pragma: no cover
        raise NotImplementedError


class OpenAICompatibleEmbeddingProvider(EmbeddingProvider):
    """读取 ``ZHIFUTONG_EMBED_*`` 的 OpenAI 兼容向量化实现。

    适配 DashScope（千问）/ OpenAI 等兼容 ``/embeddings`` 的服务。无 key 时不可用。
    """

    name = "openai_compatible"

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout_sec: Optional[int] = None,
    ) -> None:
        self.api_key = (api_key if api_key is not None else settings.embed_api_key) or ""
        self.base_url = (base_url if base_url is not None else settings.embed_base_url) or ""
        self.model = (model if model is not None else settings.embed_model) or ""
        self.timeout_sec = timeout_sec if timeout_sec is not None else settings.embed_timeout_sec

    def is_available(self) -> bool:
        return bool(self.api_key and self.base_url and self.model)

    def _create_client(self):
        try:
            from openai import OpenAI
        except Exception:
            return None
        if not self.is_available():
            return None
        try:
            return OpenAI(
                api_key=self.api_key,
                base_url=self.base_url,
                timeout=float(self.timeout_sec),
                max_retries=0,
            )
        except Exception:
            return None

    def embed(self, texts: Sequence[str]) -> Optional[List[List[float]]]:
        cleaned = [str(text or "") for text in (texts or [])]
        if not cleaned:
            return None

        client = self._create_client()
        if client is None:
            return None

        try:
            response = client.embeddings.create(model=self.model, input=cleaned)
            vectors = [list(item.embedding) for item in response.data]
        except Exception:
            return None

        if len(vectors) != len(cleaned) or not all(vectors):
            return None
        return vectors


# 本地 fastembed 模型进程内单例：首次嵌入时加载一次，后续复用，避免重复初始化开销。
_LOCAL_MODEL_LOCK = threading.Lock()
_LOCAL_MODEL_CACHE: dict = {}


class LocalEmbeddingProvider(EmbeddingProvider):
    """基于 fastembed 的本地向量化实现（onnx，无需 key，不依赖 torch）。

    懒加载：仅在首次 ``embed`` 时导入 fastembed 并加载模型；模型按名称做进程内单例缓存。
    fastembed 不可用 / 加载失败 / 嵌入异常 → 一律返回 ``None``（不抛错），触发关键词兜底。
    """

    name = "local_fastembed"

    def __init__(self, model: Optional[str] = None) -> None:
        self.model = (model if model is not None else settings.local_embed_model) or ""

    def is_available(self) -> bool:
        if not self.model:
            return False
        try:
            import importlib.util

            return importlib.util.find_spec("fastembed") is not None
        except Exception:
            return False

    def _get_model(self):
        """加载（或复用）fastembed 模型；失败返回 None。进程内按模型名单例。"""

        if not self.model:
            return None
        cached = _LOCAL_MODEL_CACHE.get(self.model)
        if cached is not None:
            return cached
        with _LOCAL_MODEL_LOCK:
            cached = _LOCAL_MODEL_CACHE.get(self.model)
            if cached is not None:
                return cached
            try:
                from fastembed import TextEmbedding

                model = TextEmbedding(model_name=self.model)
            except Exception:
                return None
            _LOCAL_MODEL_CACHE[self.model] = model
            return model

    def embed(self, texts: Sequence[str]) -> Optional[List[List[float]]]:
        cleaned = [str(text or "") for text in (texts or [])]
        if not cleaned:
            return None

        model = self._get_model()
        if model is None:
            return None

        try:
            # fastembed 返回 numpy 向量的生成器，转为 List[List[float]]。
            vectors = [list(map(float, vec)) for vec in model.embed(cleaned)]
        except Exception:
            return None

        if len(vectors) != len(cleaned) or not all(vectors):
            return None
        return vectors


def get_default_embedding_provider() -> Optional[EmbeddingProvider]:
    """按当前配置返回可用 provider；RAG 未就绪时返回 None（触发关键词兜底）。

    provider=openai 仅用 OpenAI 兼容；=local 仅用本地 fastembed；
    =auto（默认）优先 OpenAI 兼容（有 key），否则本地 fastembed。
    """

    if not settings.rag_ready:
        return None

    mode = settings.embed_provider

    if mode == "openai":
        provider = OpenAICompatibleEmbeddingProvider()
        return provider if provider.is_available() else None

    if mode == "local":
        local = LocalEmbeddingProvider()
        return local if local.is_available() else None

    # auto：有 OpenAI 兼容 key 优先用之，否则退本地 fastembed。
    openai_provider = OpenAICompatibleEmbeddingProvider()
    if openai_provider.is_available():
        return openai_provider
    local = LocalEmbeddingProvider()
    return local if local.is_available() else None


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """余弦相似度；维度不匹配或零向量时返回 0.0。任何异常吞掉返回 0.0。"""

    try:
        import numpy as np

        a = np.asarray(vec_a, dtype=float)
        b = np.asarray(vec_b, dtype=float)
        if a.shape != b.shape or a.size == 0:
            return 0.0
        norm = float(np.linalg.norm(a) * np.linalg.norm(b))
        if norm == 0.0:
            return 0.0
        return float(np.dot(a, b) / norm)
    except Exception:
        return 0.0
