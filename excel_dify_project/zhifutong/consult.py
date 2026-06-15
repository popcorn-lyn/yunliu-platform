"""Knowledge-base retrieval for student consultation questions."""

import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

from .config import settings
from .documents import extract_docx_text, split_text_chunks


def _consult_signature() -> tuple:
    if not settings.consult_dir.is_dir():
        return ()

    return tuple(
        (path.name, path.stat().st_mtime_ns, path.stat().st_size)
        for path in sorted(settings.consult_dir.glob("*.docx"))
        if path.is_file()
    )


@lru_cache(maxsize=8)
def _load_consult_knowledge_cached(signature: tuple) -> tuple:
    knowledge = []

    for filename, _, _ in signature:
        file_path = settings.consult_dir / filename
        if not file_path.is_file() or file_path.suffix.lower() != ".docx":
            continue

        text = extract_docx_text(file_path)
        for chunk in split_text_chunks(text):
            knowledge.append({
                "source": Path(filename).name,
                "content": chunk
            })

    return tuple(tuple(item.items()) for item in knowledge)


def load_consult_knowledge() -> List[Dict[str, str]]:
    return [dict(item) for item in _load_consult_knowledge_cached(_consult_signature())]


def score_chunk(question: str, content: str) -> int:
    question = question.strip()
    if not question:
        return 0

    score = 0
    content_lower = content.lower()
    question_lower = question.lower()

    for term in re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z0-9]+", question_lower):
        if term in content_lower:
            score += len(term) * 3

    business_terms = [
        "网签", "纸质", "三方", "协议", "offer", "解约", "空白三方",
        "推荐表", "档案", "户籍", "派遣", "盖章", "签字", "就业网",
        "自助打印", "报到证", "应届生", "科研助理"
    ]

    for term in business_terms:
        if term in question and term in content:
            score += 12

    return score


def answer_consult_question(question: str) -> Dict[str, Any]:
    knowledge = load_consult_knowledge()
    scored = []

    for item in knowledge:
        score = score_chunk(question, item["content"])
        if score > 0:
            scored.append((score, item))

    scored.sort(key=lambda x: x[0], reverse=True)
    top_items = [item for _, item in scored[:3]]

    if not top_items:
        return {
            "status": "not_found",
            "answer": "暂未在现有咨询资料中检索到足够匹配的内容。建议补充对应办事指南，或转人工确认后再答复学生。",
            "sources": [],
            "llm_prompt": build_consult_llm_prompt(question, [])
        }

    source_text = "\n\n".join(item["content"] for item in top_items)
    answer = (
        "根据现有业务资料，可按以下口径答复：\n\n"
        f"{source_text}\n\n"
        "答复学生时建议提醒其以学校就业网当前页面和学生服务大厅最新要求为准；涉及个案权限、系统异常或材料缺失的，转学生文化中心220室或相关负责老师进一步核实。"
    )

    return {
        "status": "success",
        "answer": answer,
        "sources": list(dict.fromkeys(item["source"] for item in top_items)),
        "llm_prompt": build_consult_llm_prompt(question, top_items)
    }


def build_consult_llm_prompt(question: str, references: List[Dict[str, str]]) -> str:
    ref_text = "\n\n".join(
        f"资料来源：{item['source']}\n{item['content']}"
        for item in references
    ) or "现有资料未命中，请提示需要人工核实。"

    return (
        "你是高校学生服务中心咨询助手。请只依据下面的业务资料回答学生问题，"
        "不要编造流程、地点、电话或政策。回答要口语清楚、步骤明确，最后提醒以学校最新通知为准。\n\n"
        f"学生问题：{question}\n\n"
        f"业务资料：\n{ref_text}"
    )
