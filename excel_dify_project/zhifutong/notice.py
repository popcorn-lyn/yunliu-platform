"""Formal notice drafting helpers."""

from datetime import datetime
from typing import Callable, Dict


DEFAULT_NOTICE_TYPE = "催报通知"


def _clean(value: str, default: str) -> str:
    return (value or default).strip()


def _sign() -> str:
    return "学生服务中心（学生就业指导中心）"


def _date_text() -> str:
    return datetime.now().strftime("%Y年%m月%d日")


def _render_urge(topic: str, audience: str, deadline: str) -> str:
    return (
        f"关于{topic}的通知\n\n"
        f"{audience}：\n\n"
        f"为准确掌握毕业生就业工作进展，提升就业数据统计与分析质量，请各单位按要求完成{topic}相关工作。"
        "现将有关事项通知如下：\n\n"
        "一、报送内容\n"
        "请各单位认真核对毕业生就业去向、签约状态、升学出国、待就业及未登记等信息，确保数据真实、完整、准确。\n\n"
        "二、报送要求\n"
        f"请于{deadline}完成报送。数据报送前应做好学院内部审核，发现异常字段、重复记录或信息缺失的，应及时更正。\n\n"
        "三、工作要求\n"
        "请各单位高度重视毕业生就业数据报送工作，明确专人负责，持续跟进未落实毕业生情况，分类做好就业指导、岗位推荐和政策咨询服务。\n\n"
        f"{_sign()}\n"
        f"{_date_text()}"
    )


def _render_meeting(topic: str, audience: str, deadline: str) -> str:
    return (
        f"关于召开{topic}会议的通知\n\n"
        f"{audience}：\n\n"
        f"为统筹推进{topic}相关工作，研究解决近期重点问题，现定于{deadline}召开专题会议。"
        "有关安排通知如下：\n\n"
        "一、会议主题\n"
        f"围绕{topic}工作进展、重点任务和协同安排开展交流部署。\n\n"
        "二、参会人员\n"
        "请各单位分管负责同志、具体经办人员按要求参会，并提前准备相关工作材料。\n\n"
        "三、会议要求\n"
        "请参会人员按时参加，结合本单位实际准备发言要点。确因特殊情况不能参会的，请提前报备。\n\n"
        f"{_sign()}\n"
        f"{_date_text()}"
    )


def _render_check(topic: str, audience: str, deadline: str) -> str:
    return (
        f"关于开展{topic}核查工作的通知\n\n"
        f"{audience}：\n\n"
        f"为进一步提高基础数据质量，及时发现并纠正异常情况，现组织开展{topic}核查工作。"
        "具体事项如下：\n\n"
        "一、核查范围\n"
        "重点核查数据完整性、字段一致性、证明材料匹配情况及前后口径差异。\n\n"
        "二、核查方式\n"
        "各单位应采取系统比对、台账复核、材料抽查等方式逐项核实，并形成问题清单。\n\n"
        "三、反馈时限\n"
        f"请于{deadline}前完成核查并反馈整改情况。对发现的问题，应明确责任人和完成时限。\n\n"
        f"{_sign()}\n"
        f"{_date_text()}"
    )


def _render_bulletin(topic: str, audience: str, deadline: str) -> str:
    return (
        f"{topic}情况通报\n\n"
        f"{audience}：\n\n"
        f"根据近期工作调度和数据汇总情况，现将{topic}有关情况通报如下：\n\n"
        "一、总体情况\n"
        "各单位能够按照学校工作部署推进相关任务，整体进展平稳，部分环节仍需持续加强。\n\n"
        "二、主要问题\n"
        "个别单位存在数据更新不及时、材料口径不一致、跟进记录不完整等情况，影响后续统计分析和服务保障。\n\n"
        "三、下一步安排\n"
        f"请相关单位对照通报内容，于{deadline}前完成整改提升，并将后续进展纳入常态化跟踪。\n\n"
        f"{_sign()}\n"
        f"{_date_text()}"
    )


def _render_summary(topic: str, audience: str, deadline: str) -> str:
    return (
        f"{topic}工作总结\n\n"
        f"报送单位：{audience}\n"
        f"完成时限：{deadline}\n\n"
        "一、工作概况\n"
        f"围绕{topic}，各单位按照学校统一部署推进任务落实，持续完善工作台账和过程记录。\n\n"
        "二、主要成效\n"
        "通过集中梳理、分类指导和重点跟进，相关数据质量和服务响应效率得到提升，重点群体帮扶更加精准。\n\n"
        "三、经验做法\n"
        "坚持数据驱动与人工复核相结合，建立问题清单、责任清单和闭环反馈机制，推动工作要求落到具体环节。\n\n"
        "四、后续计划\n"
        "下一步将继续完善动态监测机制，强化跨部门协同，及时总结可复制经验并改进薄弱环节。\n\n"
        f"{_sign()}\n"
        f"{_date_text()}"
    )


TemplateRenderer = Callable[[str, str, str], str]

NOTICE_TEMPLATES: Dict[str, Dict[str, object]] = {
    "催报通知": {
        "id": "notice.urge.v1",
        "name": "催报通知",
        "description": "用于催促单位按时报送、补正或反馈材料。",
        "renderer": _render_urge,
    },
    "会议通知": {
        "id": "notice.meeting.v1",
        "name": "会议通知",
        "description": "用于发布会议主题、参会人员和会议要求。",
        "renderer": _render_meeting,
    },
    "核查通知": {
        "id": "notice.check.v1",
        "name": "核查通知",
        "description": "用于组织数据、材料或工作落实情况核查。",
        "renderer": _render_check,
    },
    "情况通报": {
        "id": "notice.bulletin.v1",
        "name": "情况通报",
        "description": "用于通报阶段性进展、问题和后续安排。",
        "renderer": _render_bulletin,
    },
    "工作总结": {
        "id": "notice.summary.v1",
        "name": "工作总结",
        "description": "用于形成工作成效、经验做法和后续计划总结。",
        "renderer": _render_summary,
    },
}

NOTICE_TYPE_ALIASES = {
    "催报": "催报通知",
    "催办通知": "催报通知",
    "会议": "会议通知",
    "核查": "核查通知",
    "通报": "情况通报",
    "总结": "工作总结",
}


def _resolve_notice_type(notice_type: str) -> str:
    requested = _clean(notice_type, DEFAULT_NOTICE_TYPE)
    if requested in NOTICE_TEMPLATES:
        return requested
    return NOTICE_TYPE_ALIASES.get(requested, DEFAULT_NOTICE_TYPE)


def build_notice_package(
    topic: str,
    audience: str,
    deadline: str,
    notice_type: str = DEFAULT_NOTICE_TYPE,
) -> Dict[str, object]:
    """Build a structured notice package for API consumers."""
    topic = _clean(topic, "报送就业相关材料")
    audience = _clean(audience, "各学部、学院")
    deadline = _clean(deadline, "规定时间前")
    resolved_type = _resolve_notice_type(notice_type)
    template = NOTICE_TEMPLATES[resolved_type]
    renderer = template["renderer"]
    text = renderer(topic, audience, deadline)  # type: ignore[operator]

    return {
        "notice_type": resolved_type,
        "requested_type": _clean(notice_type, DEFAULT_NOTICE_TYPE),
        "template": {
            "id": template["id"],
            "name": template["name"],
            "description": template["description"],
            "fallback": resolved_type != _clean(notice_type, DEFAULT_NOTICE_TYPE),
        },
        "metadata": {
            "topic": topic,
            "audience": audience,
            "deadline": deadline,
            "generated_at": datetime.now().isoformat(timespec="seconds"),
        },
        "text": text,
    }


def build_notice_text(
    topic: str,
    audience: str,
    deadline: str,
    notice_type: str = DEFAULT_NOTICE_TYPE,
) -> str:
    return build_notice_package(topic, audience, deadline, notice_type)["text"]  # type: ignore[return-value]

