"""Knowledge-base retrieval for student consultation questions."""

import re
from hashlib import sha1
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .config import settings
from .documents import extract_document_text
from .embeddings import cosine_similarity, get_default_embedding_provider
from .llm import answer_with_context
from .security import guard_llm_prompt, redact_sensitive_text


SUPPORTED_CONSULT_SUFFIXES = {".docx", ".pdf", ".txt", ".md", ".markdown"}
MIN_RELEVANCE_SCORE = 12
MAX_REFERENCE_CHARS = 700
# 分块目标：语义小块 200–500 字。超过 MAX 触发硬切，达到 TARGET 即可在步骤/段落边界软切。
TARGET_CHUNK_CHARS = 400
MAX_SECTION_CHARS = 500
# 过短的碎片（标题残片、单行噪声）直接丢弃，避免污染检索。
MIN_CHUNK_CHARS = 30
TOP_K = 3


def _consult_signature() -> tuple:
    if not settings.consult_dir.is_dir():
        return ()

    return tuple(
        (path.name, path.stat().st_mtime_ns, path.stat().st_size)
        for path in sorted(settings.consult_dir.iterdir())
        if path.is_file() and path.suffix.lower() in SUPPORTED_CONSULT_SUFFIXES
    )


@lru_cache(maxsize=8)
def _load_consult_knowledge_cached(signature: tuple) -> tuple:
    knowledge: List[Dict[str, str]] = []

    for filename, _, _ in signature:
        file_path = settings.consult_dir / filename
        if not file_path.is_file() or file_path.suffix.lower() not in SUPPORTED_CONSULT_SUFFIXES:
            continue

        text = extract_consult_text(file_path)
        knowledge.extend(split_consult_sections(text, Path(filename).name))

    knowledge = _dedupe_chunks(knowledge)
    return tuple(tuple(item.items()) for item in knowledge)


def _content_hash(content: str) -> str:
    """按内容归一化后求哈希：去掉所有空白，使「相同正文不同换行/缩进」判为同一块。"""

    normalized = re.sub(r"\s+", "", content or "")
    return sha1(normalized.encode("utf-8")).hexdigest()


def _dedupe_chunks(chunks: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """按内容哈希合并重复块（不动磁盘文件）。

    两份值班文档存在大量重复段落；保留首次出现的块，并在其 ``source`` 上合并
    其余来源文件名（去重、稳定顺序），便于引用时仍能体现「多文件共有」。
    """

    seen: Dict[str, Dict[str, str]] = {}
    order: List[str] = []
    for chunk in chunks:
        digest = _content_hash(chunk["content"])
        if digest not in seen:
            seen[digest] = dict(chunk)
            seen[digest]["_sources"] = [chunk["source"]]
            order.append(digest)
        else:
            existing = seen[digest]
            if chunk["source"] not in existing["_sources"]:
                existing["_sources"].append(chunk["source"])

    result: List[Dict[str, str]] = []
    for digest in order:
        item = seen[digest]
        sources = item.pop("_sources", [item["source"]])
        # 保留首个来源为主 source（兼容既有契约），多来源时合并展示。
        item["source"] = "；".join(sources) if len(sources) > 1 else sources[0]
        result.append(item)
    return result


def load_consult_knowledge() -> List[Dict[str, str]]:
    """加载咨询知识块。每块附带 source/section/content 及检索/引用所需的派生字段。"""

    items: List[Dict[str, str]] = []
    for raw in _load_consult_knowledge_cached(_consult_signature()):
        item = dict(raw)
        source = item.get("source", "未知来源")
        section = item.get("section", "未命名章节")
        content = item.get("content", "")
        item.setdefault("source_file", source)
        item.setdefault("section_title", section)
        item.setdefault("snippet", make_snippet(content))
        item.setdefault("chunk_id", build_chunk_id(source, section, content))
        items.append(item)
    return items


def clear_consult_cache() -> None:
    """清空咨询知识缓存，使下次检索按目录最新内容重新加载。

    同时清空向量索引进程内缓存：语料变化（如 /consult/import）后，下次检索会基于最新
    chunk 集合重建向量矩阵（命中 npz 缓存的块复用，仅新增/变更块重新嵌入）。
    """

    _load_consult_knowledge_cached.cache_clear()
    rebuild_consult_index()


def extract_consult_text(file_path: Path) -> str:
    return extract_document_text(file_path)


def split_consult_sections(text: str, source: str) -> List[Dict[str, str]]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    sections = []
    current_title = "未命名章节"
    current_lines = []

    for line in lines:
        if _is_section_heading(line) or _is_question_heading(line):
            _append_section(sections, source, current_title, current_lines)
            current_title = _clean_section_title(line)
            current_lines = [line] if _is_question_heading(line) else []
            continue

        current_lines.append(line)

    _append_section(sections, source, current_title, current_lines)
    return sections


def _append_section(
    sections: List[Dict[str, str]],
    source: str,
    title: str,
    lines: List[str],
) -> None:
    content = "\n".join(lines).strip()
    if not content:
        return

    chunks = _split_large_section(content)
    # 过短碎片：能并入相邻块就并入，独立成块且仍 <30 字才丢弃，避免丢失正文。
    chunks = _merge_short_chunks(chunks)

    has_real_title = bool(title) and title != "未命名章节"
    for index, chunk in enumerate(chunks):
        # 丢弃过短碎片；但带有真实标题的「单块短答」（标题=问题，正文=简短答复）
        # 与标题合并后仍有检索价值，按 标题+正文 的总长判断，避免丢失有效问答。
        effective_len = len(chunk) + (len(title) if has_real_title else 0)
        if effective_len < MIN_CHUNK_CHARS:
            continue
        section_title = title if index == 0 else f"{title}（续{index + 1}）"
        sections.append({
            "source": source,
            "section": section_title,
            "content": chunk,
        })


def _starts_new_step(paragraph: str) -> bool:
    """段落是否是一个新步骤/列表项的起点（中文步骤、阿拉伯/中文编号、括号编号、星号要点）。"""

    return bool(
        re.match(
            r"^(第[一二三四五六七八九十]+步|步骤\s*\d+|[0-9]+[.、)]|[（(][0-9一二三四五六七八九十]+[)）]|[一二三四五六七八九十]+[、.]|[*＊·•])",
            paragraph,
        )
    )


def _split_large_section(content: str) -> List[str]:
    """把一个章节正文按段落/步骤边界切成 200–500 字的小块。

    规则：累计到 TARGET 字以上且遇到新步骤/列表项边界即软切；超过 MAX 字强制切；
    单段本身超过 MAX 字时按句号等标点再细切，保证块尽量落在目标区间。
    """

    paragraphs = [line.strip() for line in content.splitlines() if line.strip()]
    chunks: List[str] = []
    current: List[str] = []
    current_len = 0

    def flush() -> None:
        nonlocal current, current_len
        if current:
            chunks.append("\n".join(current))
            current = []
            current_len = 0

    for paragraph in paragraphs:
        # 单段过长：先冲掉已有缓冲，再把这段按标点细切，逐片累计。
        pieces = _split_long_paragraph(paragraph) if len(paragraph) > MAX_SECTION_CHARS else [paragraph]

        for piece in pieces:
            starts_step = _starts_new_step(piece)
            if current and (
                current_len + len(piece) > MAX_SECTION_CHARS
                or (starts_step and current_len >= TARGET_CHUNK_CHARS)
            ):
                flush()

            current.append(piece)
            current_len += len(piece)

            # 单片本身已撑满（来自超长段落细切），直接落块。
            if current_len >= MAX_SECTION_CHARS:
                flush()

    flush()
    return chunks


def _split_long_paragraph(paragraph: str) -> List[str]:
    """把超过 MAX 字的超长单段按中文/英文句末标点切成不超过 MAX 字的片段。"""

    sentences = re.split(r"(?<=[。！？；;!?])", paragraph)
    pieces: List[str] = []
    buf = ""
    for sentence in sentences:
        if not sentence:
            continue
        if buf and len(buf) + len(sentence) > MAX_SECTION_CHARS:
            pieces.append(buf)
            buf = ""
        buf += sentence
        if len(buf) >= MAX_SECTION_CHARS:
            pieces.append(buf)
            buf = ""
    if buf:
        pieces.append(buf)
    return pieces or [paragraph]


def _merge_short_chunks(chunks: List[str]) -> List[str]:
    """把过短（<MIN）的块并入相邻块：优先并入前一块，否则并入后一块。"""

    if len(chunks) <= 1:
        return chunks

    merged: List[str] = []
    for chunk in chunks:
        if merged and len(chunk) < MIN_CHUNK_CHARS:
            merged[-1] = f"{merged[-1]}\n{chunk}"
        else:
            merged.append(chunk)

    # 处理「首块即过短」：与后一块合并。
    if len(merged) >= 2 and len(merged[0]) < MIN_CHUNK_CHARS:
        merged[1] = f"{merged[0]}\n{merged[1]}"
        merged.pop(0)

    return merged


def _is_section_heading(line: str) -> bool:
    if len(line) > 42:
        return False

    return bool(
        re.match(r"^(#{1,6}\s+.+|[一二三四五六七八九十]+[、.].+|[0-9]+[、.]\s*[^。；;]+|第[一二三四五六七八九十0-9]+章.+|.+[:：])$", line)
    )


def _is_question_heading(line: str) -> bool:
    return bool(re.match(r"^(问|问题|Q|q)\s*[:：、.]", line))


def _clean_section_title(line: str) -> str:
    title = re.sub(r"^#{1,6}\s*", "", line).strip()
    return title.rstrip("：:") or "未命名章节"


def score_chunk(question: str, content: str, section: str = "") -> int:
    question = question.strip()
    if not question:
        return 0

    score = 0
    searchable = f"{section}\n{content}".strip()
    content_lower = searchable.lower()
    question_lower = question.lower()

    for term in _query_terms(question_lower):
        if term in content_lower:
            score += len(term) * 3
            if section and term in section.lower():
                score += len(term) * 2

    business_terms = [
        "网签", "纸质", "三方", "协议", "offer", "解约", "空白三方",
        "推荐表", "档案", "户籍", "派遣", "盖章", "签字", "就业网",
        "自助打印", "报到证", "应届生", "科研助理"
    ]

    for term in business_terms:
        if term in question and term in searchable:
            score += 12

    return score


def _query_terms(question: str) -> List[str]:
    terms = re.findall(r"[A-Za-z0-9]+", question)
    chinese_parts = re.findall(r"[\u4e00-\u9fff]{2,}", question)

    for part in chinese_parts:
        terms.append(part)
        for size in (2, 3, 4):
            terms.extend(part[index:index + size] for index in range(0, len(part) - size + 1))

    return list(dict.fromkeys(term for term in terms if len(term) >= 2))


MIN_VECTOR_SCORE = 0.30

# 命中置信度门控（混合检索）：向量最高分(sim*100) 或 关键词最高分 任一达标才算命中，
# 否则视为未命中→转人工，避免对离题问题返回低相关结果。阈值由实测分界确定
# （在题：向量≥71/关键词≥132；离题：向量≤46/关键词≤16）。
VECTOR_CONFIDENT_SCORE = 55
KEYWORD_CONFIDENT_SCORE = 30


def _keyword_select(safe_question: str, knowledge: List[Dict[str, str]]) -> List[Tuple[int, Dict[str, str]]]:
    scored: List[Tuple[int, Dict[str, str]]] = []
    for normalized_item in knowledge:
        score = score_chunk(safe_question, normalized_item["content"], normalized_item["section"])
        if score >= MIN_RELEVANCE_SCORE:
            scored.append((score, normalized_item))
    scored.sort(key=lambda x: x[0], reverse=True)
    return scored[:TOP_K]


def _embedding_text(item: Dict[str, str]) -> str:
    """单个知识块用于向量化的文本：章节标题 + 正文（标题提供主题信号）。"""

    return f"{item.get('section', '')}\n{item.get('content', '')}".strip()


# 向量索引进程内缓存：避免每次检索都读盘/重算。key 为本机模型名。
_VECTOR_INDEX_CACHE: Dict[str, Dict[str, Any]] = {}


def _load_vector_cache_file(model_name: str) -> Dict[str, Any]:
    """从 ``data/consult_vectors.npz`` 读取 {hash: vector} 缓存清单（按模型名隔离）。"""

    cache_path = settings.consult_vector_cache
    if not cache_path.is_file():
        return {}
    try:
        import numpy as np

        with np.load(cache_path, allow_pickle=False) as data:
            if str(data.get("model")) != model_name:
                # 换了嵌入模型 → 旧缓存维度/语义不兼容，忽略并重建。
                return {}
            hashes = [str(h) for h in data["hashes"]]
            vectors = data["vectors"]
        return {h: vectors[i] for i, h in enumerate(hashes)}
    except Exception:
        return {}


def _save_vector_cache_file(model_name: str, hash_to_vec: Dict[str, Any]) -> None:
    """把 {hash: vector} 持久化到 ``data/consult_vectors.npz``（含模型名）。异常静默。"""

    try:
        import numpy as np

        settings.data_dir.mkdir(parents=True, exist_ok=True)
        hashes = list(hash_to_vec.keys())
        if hashes:
            vectors = np.asarray([hash_to_vec[h] for h in hashes], dtype=np.float32)
        else:
            vectors = np.zeros((0, 0), dtype=np.float32)
        np.savez(
            settings.consult_vector_cache,
            model=np.asarray(model_name),
            hashes=np.asarray(hashes),
            vectors=vectors,
        )
    except Exception:
        return


def _build_vector_index(
    knowledge: List[Dict[str, str]],
    provider,
) -> Optional[Any]:
    """为全部 chunk 构建/复用向量矩阵（增量更新 + npz 缓存）。

    - 按 chunk 内容哈希做清单：命中缓存的复用，仅对新增/变更块调用 ``provider.embed``。
    - 语料变化（哈希集合变化）触发增量嵌入并回写缓存。
    - 返回与 ``knowledge`` 顺序对齐的 numpy 矩阵；provider/numpy 异常时返回 None（关键词兜底）。
    """

    if not knowledge:
        return None

    try:
        import numpy as np
    except Exception:
        return None

    model_name = getattr(provider, "model", "") or provider.name
    texts = [_embedding_text(item) for item in knowledge]
    hashes = [_content_hash(text) for text in texts]

    # 进程内缓存：模型名 + 哈希序列完全一致则直接复用矩阵。
    cached = _VECTOR_INDEX_CACHE.get(model_name)
    if cached is not None and cached.get("hashes") == hashes:
        return cached["matrix"]

    # 读盘缓存（{hash: vector}），命中即复用，未命中的批量嵌入。
    hash_to_vec = _load_vector_cache_file(model_name)
    missing_idx = [i for i, h in enumerate(hashes) if h not in hash_to_vec]

    if missing_idx:
        new_vectors = provider.embed([texts[i] for i in missing_idx])
        if not new_vectors or len(new_vectors) != len(missing_idx):
            return None
        for slot, vec in zip(missing_idx, new_vectors):
            hash_to_vec[hashes[slot]] = np.asarray(vec, dtype=np.float32)

    try:
        matrix = np.asarray([hash_to_vec[h] for h in hashes], dtype=np.float32)
    except Exception:
        return None
    if matrix.ndim != 2 or matrix.shape[0] != len(knowledge):
        return None

    if missing_idx:
        # 只保留当前语料用到的哈希，顺带清掉过期块的向量，控制缓存体积。
        _save_vector_cache_file(model_name, {h: hash_to_vec[h] for h in hashes})

    _VECTOR_INDEX_CACHE[model_name] = {"hashes": hashes, "matrix": matrix}
    return matrix


def rebuild_consult_index() -> None:
    """清空向量索引进程内缓存（语料变化/导入后调用，下次检索按最新语料重建）。"""

    _VECTOR_INDEX_CACHE.clear()


def _vector_select(
    safe_question: str,
    knowledge: List[Dict[str, str]],
    provider,
) -> Optional[List[Tuple[int, Dict[str, str]]]]:
    """向量余弦 top-k 检索（基于缓存索引）。provider 不可用/异常时返回 None，触发关键词兜底。"""

    if not knowledge:
        return None

    try:
        import numpy as np

        matrix = _build_vector_index(knowledge, provider)
        if matrix is None:
            return None

        query_vectors = provider.embed([safe_question])
        if not query_vectors or len(query_vectors) != 1:
            return None
        query_vec = query_vectors[0]

        scored: List[Tuple[int, Dict[str, str]]] = []
        for item, vec in zip(knowledge, matrix):
            similarity = cosine_similarity(query_vec, vec)
            if similarity >= MIN_VECTOR_SCORE:
                # 归一化为整数分值，复用既有 citation/score 字段契约。
                scored.append((int(round(similarity * 100)), item))
        scored.sort(key=lambda x: x[0], reverse=True)
        return scored[:TOP_K]
    except Exception:
        return None


def _merge_hybrid(
    vector_scored: List[Tuple[int, Dict[str, str]]],
    keyword_scored: List[Tuple[int, Dict[str, str]]],
    top_k: int = TOP_K,
) -> List[Tuple[int, Dict[str, str]]]:
    """倒数排名融合(RRF)合并向量与关键词两路结果——标度无关，兼得精准与召回。"""

    rrf_k = 60
    fused: Dict[str, float] = {}
    holder: Dict[str, Dict[str, str]] = {}

    def key_of(item: Dict[str, str]) -> str:
        return f"{item.get('section', '')}|{item.get('content', '')[:80]}"

    for ranked_list in (vector_scored, keyword_scored):
        for rank, (_, item) in enumerate(ranked_list):
            key = key_of(item)
            fused[key] = fused.get(key, 0.0) + 1.0 / (rrf_k + rank + 1)
            holder.setdefault(key, item)

    ordered = sorted(fused.items(), key=lambda kv: kv[1], reverse=True)[:top_k]
    return [(int(round(score * 1000)), holder[key]) for key, score in ordered]


def select_relevant_chunks(
    safe_question: str,
    knowledge: List[Dict[str, str]],
) -> Tuple[List[Tuple[int, Dict[str, str]]], str]:
    """混合检索：RAG 可用时融合向量+关键词(RRF)；否则关键词兜底。返回 (top_scored, retrieval_mode)。"""

    keyword_scored = _keyword_select(safe_question, knowledge)
    provider = get_default_embedding_provider()
    if provider is not None:
        vector_scored = _vector_select(safe_question, knowledge, provider)
        if vector_scored is not None:
            # 置信度门控：向量/关键词最高分均低于阈值 → 视为未命中（返回空），
            # 触发 answer_consult_question 的 not_found/转人工，绝不对离题问题返回低相关结果。
            best_vec = vector_scored[0][0] if vector_scored else 0
            best_kw = keyword_scored[0][0] if keyword_scored else 0
            if best_vec < VECTOR_CONFIDENT_SCORE and best_kw < KEYWORD_CONFIDENT_SCORE:
                return [], "hybrid"
            return _merge_hybrid(vector_scored, keyword_scored), "hybrid"

    return keyword_scored, "keyword"


def answer_consult_question(question: str) -> Dict[str, Any]:
    question_guard = guard_llm_prompt(question)
    safe_question = question_guard["text"]
    knowledge = [
        {
            "source": item.get("source", "未知来源"),
            "section": item.get("section", "未命名章节"),
            "content": item.get("content", ""),
        }
        for item in load_consult_knowledge()
    ]

    top_scored, retrieval_mode = select_relevant_chunks(safe_question, knowledge)
    top_items = [item for _, item in top_scored]
    sources_detail = [
        build_source_detail(item, score)
        for score, item in top_scored
    ]

    if not top_items:
        prompt_guard = guard_llm_prompt(build_consult_llm_prompt(question, [], redact=False))
        return {
            "status": "not_found",
            "retrieval_status": "not_found",
            "retrieval_mode": retrieval_mode,
            "answer": "暂未在现有咨询资料中检索到足够匹配的内容。建议补充对应办事指南，或转人工确认后再答复学生。",
            "answer_llm": "",
            "sources": [],
            "sources_detail": [],
            "citations": [],
            "handoff_required": True,
            "redaction": prompt_guard["redaction"],
            "llm_prompt": prompt_guard["text"]
        }

    source_text = "\n\n".join(
        f"[{index}] {detail['source']} / {detail['section']}\n{detail['snippet']}"
        for index, detail in enumerate(sources_detail, start=1)
    )
    answer = (
        "根据现有业务资料，可按以下口径答复：\n\n"
        f"{source_text}\n\n"
        "答复学生时建议提醒其以学校就业网当前页面和学生服务大厅最新要求为准；涉及个案权限、系统异常或材料缺失的，转学生文化中心220室或相关负责老师进一步核实。"
    )

    prompt_guard = guard_llm_prompt(build_consult_llm_prompt(question, top_items, redact=False))

    # 调 DeepSeek 基于命中片段生成更口语化的答复（追加字段，保留原 answer 兼容）。
    # question 与 contexts 均已脱敏（safe_question / sources_detail.snippet）。
    llm_contexts = [
        f"{detail['source']} / {detail['section']}\n{detail['snippet']}"
        for detail in sources_detail
    ]
    answer_llm = answer_with_context(safe_question, llm_contexts) or ""

    return {
        "status": "success",
        "retrieval_status": "hit",
        "retrieval_mode": retrieval_mode,
        "answer": answer,
        "answer_llm": answer_llm,
        "sources": list(dict.fromkeys(item["source"] for item in top_items)),
        "sources_detail": sources_detail,
        "citations": [build_citation(detail) for detail in sources_detail],
        "handoff_required": False,
        "redaction": prompt_guard["redaction"],
        "llm_prompt": prompt_guard["text"]
    }


def build_source_detail(item: Dict[str, str], score: int) -> Dict[str, Any]:
    source = redact_sensitive_text(item["source"])
    section = redact_sensitive_text(item.get("section", "未命名章节"))
    snippet = make_snippet(redact_sensitive_text(item.get("content", "")))

    return {
        "source": source,
        "source_file": source,
        "section": section,
        "section_title": section,
        "snippet": snippet,
        "score": score,
        "chunk_id": build_chunk_id(source, section, snippet),
    }


def build_citation(detail: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "source_file": detail["source_file"],
        "section_title": detail["section_title"],
        "snippet": detail["snippet"],
        "score": detail["score"],
        "chunk_id": detail["chunk_id"],
    }


def build_chunk_id(source: str, section: str, content: str) -> str:
    digest = sha1(f"{source}\n{section}\n{content}".encode("utf-8")).hexdigest()[:12]
    return f"consult:{digest}"


def make_snippet(content: str, max_chars: int = MAX_REFERENCE_CHARS) -> str:
    normalized = re.sub(r"\n{3,}", "\n\n", content).strip()
    if len(normalized) <= max_chars:
        return normalized
    return normalized[:max_chars].rstrip() + "..."


def build_consult_llm_prompt(question: str, references: List[Dict[str, str]], redact: bool = True) -> str:
    def safe_text(value: Any) -> str:
        text = str(value or "")
        return redact_sensitive_text(text) if redact else text

    safe_question = safe_text(question)
    ref_text = "\n\n".join(
        f"资料来源：{safe_text(item['source'])}\n"
        f"章节：{safe_text(item.get('section', '未命名章节'))}\n"
        f"引用片段：{make_snippet(safe_text(item['content']))}"
        for item in references
    ) or "现有资料未命中，请提示需要人工核实。"

    return (
        "你是高校学生服务中心咨询助手。请只依据下面的业务资料回答学生问题，"
        "不要编造流程、地点、电话或政策。回答要口语清楚、步骤明确，最后提醒以学校最新通知为准。\n\n"
        f"学生问题：{safe_question}\n\n"
        f"业务资料：\n{ref_text}"
    )
