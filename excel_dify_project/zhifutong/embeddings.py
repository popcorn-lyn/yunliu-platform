"""可插拔 Embedding 接口与 OpenAI 兼容实现。

本次仅提供接口 + 一个 OpenAI 兼容（DashScope / OpenAI）provider：
- 未配置 key 或 RAG 未开启 → ``get_default_embedding_provider()`` 返回 ``None``，
  consult 检索自动回退到现有关键词检索。
- 不引入 torch / 本地模型；任何异常都吞掉返回 ``None``，绝不抛错。
"""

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


def get_default_embedding_provider() -> Optional[EmbeddingProvider]:
    """按当前配置返回可用 provider；RAG 未就绪时返回 None（触发关键词兜底）。"""

    if not settings.rag_ready:
        return None
    provider = OpenAICompatibleEmbeddingProvider()
    return provider if provider.is_available() else None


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
