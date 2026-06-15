"""Reusable LLM prompt templates for generated office materials."""

from typing import Any, Dict, List, Optional


def render_quality_checks(quality_checks: Optional[List[Dict[str, Any]]] = None) -> str:
    if not quality_checks:
        return "暂无质量检查问题。"

    return "\n".join(
        f"- {item['check']}[{item['status']}]: {item['message']}"
        for item in quality_checks
    )


def build_brief_polish_prompt(
    brief_text: str,
    stat: Dict[str, Any],
    quality_checks: Optional[List[Dict[str, Any]]] = None,
) -> str:
    return (
        "你是高校学生服务中心就业简报撰写助手。请依据下方统计数据和简报初稿进行润色，"
        "保持正式、稳健、客观的校内简报文风。\n"
        "【硬性要求】必须原样保留简报中所有含数字的表述（例如“共8人”“已落实5人”“待落实3人”"
        "“去向落实率62.50%”“本科3人”“硕士2人”等）：数字本身及其紧邻的量词、百分号、前后用词一律"
        "不得改写、不得调整顺序、不得增删字，只润色这些数字短语以外的叙述性文字。"
        "不改变任何统计数字，不虚构去年同期数据、招聘场次或领导活动。"
        "如需补充内容，请用“建议补充：”标注，便于老师人工确认。\n\n"
        f"统计口径：毕业生总数{stat['total_count']}人，已落实{stat['implemented_count']}人，"
        f"未落实{stat['unimplemented_count']}人，落实率{stat['implementation_rate']}。\n\n"
        f"质量检查：\n{render_quality_checks(quality_checks)}\n\n"
        f"简报初稿：\n{brief_text}"
    )


def build_notice_polish_prompt(notice_text: str, notice_package: Optional[Dict[str, Any]] = None) -> str:
    notice_type = (notice_package or {}).get("notice_type", "通知")
    template = (notice_package or {}).get("template", {})
    template_name = template.get("name", notice_type) if isinstance(template, dict) else notice_type

    return (
        "请将以下通知初稿润色为高校行政通知文风，要求标题准确、事项清楚、语气正式，"
        "不要改变时间、对象和核心要求，不要新增未提供的会议地点、联系人、电话或政策依据。\n\n"
        f"通知类型：{notice_type}\n"
        f"模板名称：{template_name}\n\n"
        f"通知初稿：\n{notice_text}"
    )
