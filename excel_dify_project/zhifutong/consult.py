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
MAX_SECTION_CHARS = 900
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
    knowledge = []

    for filename, _, _ in signature:
        file_path = settings.consult_dir / filename
        if not file_path.is_file() or file_path.suffix.lower() not in SUPPORTED_CONSULT_SUFFIXES:
            continue

        text = extract_consult_text(file_path)
        knowledge.extend(split_consult_sections(text, Path(filename).name))

    return tuple(tuple(item.items()) for item in knowledge)


def load_consult_knowledge() -> List[Dict[str, str]]:
    return [dict(item) for item in _load_consult_knowledge_cached(_consult_signature())]


def clear_consult_cache() -> None:
    """清空咨询知识缓存，使下次检索按目录最新内容重新加载。"""

    _load_consult_knowledge_cached.cache_clear()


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

    for index, chunk in enumerate(_split_large_section(content)):
        section_title = title if index == 0 else f"{title}（续{index + 1}）"
        sections.append({
            "source": source,
            "section": section_title,
            "content": chunk,
        })


def _split_large_section(content: str) -> List[str]:
    paragraphs = [line.strip() for line in content.splitlines() if line.strip()]
    chunks = []
    current = []
    current_len = 0

    for paragraph in paragraphs:
        starts_new_step = bool(re.match(r"^(第[一二三四五六七八九十]+步|步骤\s*\d+|[0-9]+[.、])", paragraph))
        if current and (
            current_len + len(paragraph) > MAX_SECTION_CHARS
            or (starts_new_step and current_len > MAX_SECTION_CHARS * 0.65)
        ):
            chunks.append("\n".join(current))
            current = []
            current_len = 0

        current.append(paragraph)
        current_len += len(paragraph)

    if current:
        chunks.append("\n".join(current))

    return chunks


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


def _keyword_select(safe_question: str, knowledge: List[Dict[str, str]]) -> List[Tuple[int, Dict[str, str]]]:
    scored: List[Tuple[int, Dict[str, str]]] = []
    for normalized_item in knowledge:
        score = score_chunk(safe_question, normalized_item["content"], normalized_item["section"])
        if score >= MIN_RELEVANCE_SCORE:
            scored.append((score, normalized_item))
    scored.sort(key=lambda x: x[0], reverse=True)
    return scored[:TOP_K]


def _vector_select(
    safe_question: str,
    knowledge: List[Dict[str, str]],
    provider,
) -> Optional[List[Tuple[int, Dict[str, str]]]]:
    """向量余弦 top-k 检索。provider 不可用/异常时返回 None，触发关键词兜底。"""

    if not knowledge:
        return None

    try:
        texts = [f"{item['section']}\n{item['content']}".strip() for item in knowledge]
        vectors = provider.embed([safe_question] + texts)
        if not vectors or len(vectors) != len(texts) + 1:
            return None

        query_vec = vectors[0]
        scored: List[Tuple[int, Dict[str, str]]] = []
        for item, vec in zip(knowledge, vectors[1:]):
            similarity = cosine_similarity(query_vec, vec)
            if similarity >= MIN_VECTOR_SCORE:
                # 归一化为整数分值，复用既有 citation/score 字段契约。
                scored.append((int(round(similarity * 100)), item))
        scored.sort(key=lambda x: x[0], reverse=True)
        return scored[:TOP_K]
    except Exception:
        return None


def select_relevant_chunks(
    safe_question: str,
    knowledge: List[Dict[str, str]],
) -> Tuple[List[Tuple[int, Dict[str, str]]], str]:
    """RAG 可用则向量余弦 top-k；否则关键词检索兜底。返回 (top_scored, retrieval_mode)。"""

    provider = get_default_embedding_provider()
    if provider is not None:
        vector_scored = _vector_select(safe_question, knowledge, provider)
        if vector_scored is not None:
            return vector_scored, "vector"

    return _keyword_select(safe_question, knowledge), "keyword"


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
