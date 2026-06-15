#!/usr/bin/env python3
"""咨询 RAG 检索评测脚本（独立运行，不进 pytest）。

对比「关键词检索」与「本地向量检索（fastembed）」在 ``sample_data/consult_eval_set.json``
上的 Top-1 / Top-3 命中率。

命中定义：某个被检索到的 chunk 命中 = 该 chunk 的「章节标题 + 正文」中包含了该问题
``expected_keywords`` 的至少 N 个（N = max(2, ceil(len/2))）。
- Top-1 命中：排名第 1 的 chunk 命中。
- Top-3 命中：Top-3 内任一 chunk 命中。

用法：
    .venv/bin/python scripts/eval_rag.py

向量检索需要本地 fastembed 可用（已在 requirements.txt）。脚本会临时开启 RAG 并强制
本地 provider；若 fastembed 不可用，则只打印关键词结果并提示。
本脚本仅离线评测本地能力，不调用任何外部 API。
"""

import json
import math
import os
import sys
from pathlib import Path
from typing import Dict, List

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

EVAL_SET_PATH = PROJECT_ROOT / "sample_data" / "consult_eval_set.json"


def _load_eval_items() -> List[Dict]:
    data = json.loads(EVAL_SET_PATH.read_text(encoding="utf-8"))
    return data["items"]


def _chunk_text(item: Dict[str, str]) -> str:
    return f"{item.get('section', '')}\n{item.get('content', '')}"


# 类目核心业务词：用于「话题命中」这一与检索方式无关的判定（不偏向关键词检索）。
CATEGORY_SIGNAL_TERMS: Dict[str, List[str]] = {
    "网签": ["网签", "offer", "网上签约"],
    "三方": ["三方", "空白三方", "协议书"],
    "档案": ["档案"],
    "解约": ["解约", "违约"],
    "盖章": ["盖章", "公章", "就业章"],
    "推荐表": ["推荐表"],
}


def _keyword_hit(chunk: Dict[str, str], expected_keywords: List[str]) -> bool:
    """关键词命中：chunk 文本包含至少 N 个 expected_keywords（N=max(2, ceil(len/2))）。"""

    if not expected_keywords:
        return False
    need = max(2, math.ceil(len(expected_keywords) / 2))
    text = _chunk_text(chunk)
    matched = sum(1 for kw in expected_keywords if kw and kw in text)
    return matched >= need


def _category_hit(chunk: Dict[str, str], category: str) -> bool:
    """话题命中：chunk 文本包含该类目任一核心业务词（与问题措辞、检索方式无关）。"""

    terms = CATEGORY_SIGNAL_TERMS.get(category, [])
    if not terms:
        return False
    text = _chunk_text(chunk)
    return any(term in text for term in terms)


def _eval_mode(
    items: List[Dict],
    knowledge: List[Dict[str, str]],
    selector,
) -> Dict[str, float]:
    """返回两套指标的 Top-1/Top-3 命中率：关键词命中 + 话题命中。"""

    import zhifutong.consult as consult

    kw_t1 = kw_t3 = cat_t1 = cat_t3 = 0
    for it in items:
        safe_q = consult.guard_llm_prompt(it["question"])["text"]
        ranked = [chunk for _, chunk in selector(safe_q, knowledge)]
        top3 = ranked[:3]

        if ranked and _keyword_hit(ranked[0], it["expected_keywords"]):
            kw_t1 += 1
        if any(_keyword_hit(c, it["expected_keywords"]) for c in top3):
            kw_t3 += 1
        if ranked and _category_hit(ranked[0], it["category"]):
            cat_t1 += 1
        if any(_category_hit(c, it["category"]) for c in top3):
            cat_t3 += 1

    total = len(items) or 1
    return {
        "kw_top1": kw_t1 / total,
        "kw_top3": kw_t3 / total,
        "cat_top1": cat_t1 / total,
        "cat_top3": cat_t3 / total,
    }


def main() -> int:
    # 强制开启 RAG + 本地向量 provider（仅本进程，离线本地）。
    os.environ["ZHIFUTONG_RAG_ENABLED"] = "1"
    os.environ["ZHIFUTONG_EMBED_PROVIDER"] = "local"
    # 清掉可能存在的 OpenAI 兼容 key，确保走本地。
    os.environ.pop("ZHIFUTONG_EMBED_API_KEY", None)

    import importlib
    import zhifutong.config as cfg
    importlib.reload(cfg)
    import zhifutong.embeddings as embeddings
    importlib.reload(embeddings)
    import zhifutong.consult as consult
    importlib.reload(consult)

    items = _load_eval_items()
    knowledge = consult.load_consult_knowledge()

    print("=" * 70)
    print("咨询 RAG 检索评测：关键词 vs 本地向量（fastembed）")
    print("=" * 70)
    print(f"评测集   : {EVAL_SET_PATH.name}（{len(items)} 题）")
    print(f"知识块数 : {len(knowledge)} chunks")
    print(f"本地模型 : {cfg.settings.local_embed_model}")
    print("指标     : 关键词命中=含≥max(2,ceil(kw/2))个expected_keywords；")
    print("           话题命中=含该类目核心业务词（与措辞/检索方式无关）")
    print("-" * 70)

    # 关键词检索
    kw = _eval_mode(items, knowledge, lambda q, kn: consult._keyword_select(q, kn))

    # 本地向量检索
    provider = embeddings.get_default_embedding_provider()
    vec = None
    if provider is not None and provider.name == "local_fastembed":
        def vector_selector(q, kn):
            result = consult._vector_select(q, kn, provider)
            return result if result is not None else []

        vec = _eval_mode(items, knowledge, vector_selector)
    else:
        print("本地向量 provider 不可用（fastembed 未安装？），仅打印关键词结果。")
        print("-" * 70)

    def row(name: str, m: Dict[str, float]) -> str:
        return (
            f"{name:<10}"
            f"{m['kw_top1']:>9.1%}{m['kw_top3']:>9.1%}"
            f"{m['cat_top1']:>11.1%}{m['cat_top3']:>9.1%}"
        )

    print(f"{'模式':<10}{'KW@1':>9}{'KW@3':>9}{'话题@1':>11}{'话题@3':>9}")
    print(row("关键词", kw))
    if vec is not None:
        print(row("本地向量", vec))
        print("-" * 70)
        print(
            "向量 vs 关键词 提升： "
            f"KW@1 {vec['kw_top1'] - kw['kw_top1']:+.1%}  "
            f"KW@3 {vec['kw_top3'] - kw['kw_top3']:+.1%}  "
            f"话题@1 {vec['cat_top1'] - kw['cat_top1']:+.1%}  "
            f"话题@3 {vec['cat_top3'] - kw['cat_top3']:+.1%}"
        )
    print("=" * 70)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
