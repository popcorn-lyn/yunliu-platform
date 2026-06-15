"""测试夹具：保证离线安全。

铁律：pytest 不得真调外网。本地 .env 可能开启了 DeepSeek（ZHIFUTONG_LLM_ENABLED=1
且带真实 key），config.py 启动即 load_dotenv，因此默认强制把 LLM / Embedding 客户端
打桩为不可用，使 polish_text / answer_with_context / embed 返回 None。

需要验证 LLM 行为的用例，可在自己的测试里 monkeypatch 上层函数
（如 app_module.polish_text、consult.answer_with_context）覆盖本夹具。
"""

import pytest

from zhifutong import consult, embeddings, llm


@pytest.fixture(autouse=True)
def _offline_llm_clients(monkeypatch):
    # LLM 客户端置空 -> _chat 直接返回 None -> 上层降级到确定性逻辑。
    monkeypatch.setattr(llm, "_create_client", lambda: None)
    # Embedding provider 置空 -> consult 检索走关键词兜底，不发起网络请求。
    # 注意：consult.py 按名导入了 get_default_embedding_provider，必须在使用处(consult 模块)
    # 一并打桩，否则本地 .env 开启 RAG 时测试会触发真实向量检索，破坏离线与确定性。
    monkeypatch.setattr(embeddings, "get_default_embedding_provider", lambda: None)
    monkeypatch.setattr(consult, "get_default_embedding_provider", lambda: None, raising=False)
    yield
