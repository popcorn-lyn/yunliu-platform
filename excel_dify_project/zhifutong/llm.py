"""DeepSeek 大模型封装（OpenAI 兼容接口）。

设计铁律：
- 任何进入本模块的文本都应在调用方先经 ``guard_llm_prompt`` / ``redact_or_block_llm_text`` 脱敏。
- ``ZHIFUTONG_LLM_ENABLED=0``、缺少 api_key、调用异常或超时，一律返回 ``None``，
  由调用方降级到既有确定性逻辑，绝不抛错。
- 测试中通过 monkeypatch 替换 ``_create_client`` 或 ``polish_text`` /
  ``answer_with_context``，离线不得真调外网。
"""

from typing import List, Optional

from .config import settings


# 系统提示：约束模型只做"润色/依据资料作答"，不得改数字、不得编造。
_POLISH_SYSTEM_PROMPT = (
    "你是高校学生服务中心的公文润色助手。只做语言润色与条理优化，"
    "严禁修改、增删任何统计数字、比例、人数、日期，"
    "严禁虚构同比数据、招聘场次、领导活动、会议地点、联系人或政策依据。"
    "直接输出润色后的正文，不要添加解释。"
)

_ANSWER_SYSTEM_PROMPT = (
    "你是高校学生服务中心咨询助手。只依据用户提供的【业务资料】回答学生问题，"
    "不得编造政策、流程、电话或地点；资料未覆盖的部分要明确说明需人工核实。"
    "回答要口语清楚、步骤明确，并在末尾以"
    "“引用：[编号] 资料来源/章节”的形式给出引用，最后提醒以学校最新通知为准。"
)


def llm_available() -> bool:
    """返回当前是否具备调用外部 LLM 的条件（启用且配置齐全）。"""

    return bool(settings.llm_ready)


def _create_client():
    """构造 OpenAI 兼容客户端。缺库或配置不全时返回 None。"""

    try:
        from openai import OpenAI
    except Exception:
        return None

    if not settings.llm_ready:
        return None

    try:
        return OpenAI(
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url,
            timeout=float(settings.llm_timeout_sec),
            max_retries=0,
        )
    except Exception:
        return None


def _chat(system_prompt: str, user_prompt: str) -> Optional[str]:
    """统一的对话补全入口；任何异常/超时都吞掉返回 None。"""

    if not user_prompt or not str(user_prompt).strip():
        return None

    client = _create_client()
    if client is None:
        return None

    try:
        response = client.chat.completions.create(
            model=settings.llm_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": str(user_prompt)},
            ],
            temperature=0.2,
            timeout=float(settings.llm_timeout_sec),
        )
        content = response.choices[0].message.content
    except Exception:
        return None

    if not content or not str(content).strip():
        return None
    return str(content).strip()


def polish_text(prompt: str) -> Optional[str]:
    """对（已脱敏的）提示词调用 DeepSeek 做润色，失败返回 None。"""

    return _chat(_POLISH_SYSTEM_PROMPT, prompt)


def answer_with_context(question: str, contexts: List[str]) -> Optional[str]:
    """基于命中片段作答（已脱敏的 question 与 contexts），失败返回 None。"""

    if not question or not str(question).strip():
        return None

    cleaned = [str(item).strip() for item in (contexts or []) if str(item).strip()]
    if not cleaned:
        return None

    references = "\n\n".join(
        f"[{index}] {text}" for index, text in enumerate(cleaned, start=1)
    )
    user_prompt = (
        f"学生问题：{str(question).strip()}\n\n"
        f"业务资料（仅可依据以下内容作答）：\n{references}"
    )
    return _chat(_ANSWER_SYSTEM_PROMPT, user_prompt)
