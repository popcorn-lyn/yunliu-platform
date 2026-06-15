"""Employment brief generation helpers."""

from datetime import datetime
from typing import Any, Dict, List, Optional

import pandas as pd

from .prompt_templates import build_brief_polish_prompt


BRIEF_TEMPLATE_NAME = "就业进展情况通报模板"
BRIEF_ATTACHMENT_TITLE = "各学院（部）2026届毕业生签约进展表"
BRIEF_REVIEW_AGENT_NAME = "审核校验智能体"
FORBIDDEN_BASELINE_TERMS = ["同比", "去年同期", "较去年", "较上年", "比去年", "比上年"]


def percent_to_float(value: Any) -> float:
    if value is None:
        return 0.0
    text = str(value).replace("%", "").strip()
    try:
        return float(text)
    except Exception:
        return 0.0


def table_row_to_int(row: pd.Series, column: str) -> int:
    try:
        return int(row.get(column, 0) or 0)
    except Exception:
        return 0


def get_final_total_row(final_summary_report: pd.DataFrame) -> pd.Series:
    total_row = final_summary_report[final_summary_report["学院名称"] == "合计"]
    return total_row.iloc[0] if not total_row.empty else pd.Series(dtype=object)


def build_brief_expected_fragments(
    stat: Dict[str, Any],
    final_summary_report: Optional[pd.DataFrame] = None,
) -> List[Dict[str, str]]:
    fragments = [
        {
            "target": "毕业生总数",
            "fragment": f"共{stat['total_count']}人",
            "value": str(stat["total_count"]),
        },
        {
            "target": "已落实人数",
            "fragment": f"已落实{stat['implemented_count']}人",
            "value": str(stat["implemented_count"]),
        },
        {
            "target": "未落实人数",
            "fragment": f"待落实{stat['unimplemented_count']}人",
            "value": str(stat["unimplemented_count"]),
        },
        {
            "target": "落实率",
            "fragment": str(stat["implementation_rate"]),
            "value": str(stat["implementation_rate"]),
        },
    ]

    if final_summary_report is None:
        return fragments

    total_row = get_final_total_row(final_summary_report)
    for degree in ["本科", "硕士", "博士", "其他学历"]:
        count = table_row_to_int(total_row, f"{degree}人数")
        done = table_row_to_int(total_row, f"{degree}落实人数")
        rate = str(total_row.get(f"{degree}落实率", "0.00%"))
        if count:
            fragments.extend(
                [
                    {
                        "target": f"{degree}人数",
                        "fragment": f"{degree}{count}人",
                        "value": str(count),
                    },
                    {
                        "target": f"{degree}落实人数",
                        "fragment": f"已落实{done}人",
                        "value": str(done),
                    },
                    {"target": f"{degree}落实率", "fragment": rate, "value": rate},
                ]
            )

    return fragments


def build_brief_sections(
    stat: Dict[str, Any],
    final_summary_report: pd.DataFrame,
    issue_no: Optional[str] = None,
    report_date: Optional[str] = None,
) -> List[Dict[str, str]]:
    issue_no = issue_no or datetime.now().strftime("%y%m")
    report_date = report_date or datetime.now().strftime("%Y年%m月%d日")

    total = stat["total_count"]
    implemented = stat["implemented_count"]
    unimplemented = stat["unimplemented_count"]
    rate = stat["implementation_rate"]

    total_row = get_final_total_row(final_summary_report)

    degree_sentences = []
    for degree in ["本科", "硕士", "博士", "其他学历"]:
        count = table_row_to_int(total_row, f"{degree}人数")
        done = table_row_to_int(total_row, f"{degree}落实人数")
        degree_rate = total_row.get(f"{degree}落实率", "0.00%")
        if count:
            degree_sentences.append(f"{degree}{count}人，已落实{done}人，毕业去向落实率{degree_rate}")

    college_summary = stat["college_summary"].copy()
    college_summary["_rate_value"] = college_summary["去向落实率"].apply(percent_to_float)
    high_colleges = college_summary.sort_values("_rate_value", ascending=False).head(5)
    low_colleges = college_summary.sort_values(["未落实人数", "_rate_value"], ascending=[False, True]).head(5)

    high_text = "、".join(
        f"{row['学院名称']}（{row['去向落实率']}）"
        for _, row in high_colleges.iterrows()
    ) or "暂无"
    low_text = "、".join(
        f"{row['学院名称']}（未落实{int(row['未落实人数'])}人，落实率{row['去向落实率']}）"
        for _, row in low_colleges.iterrows()
    ) or "暂无"
    degree_text = "；".join(degree_sentences) if degree_sentences else "分学历数据详见附件"

    return [
        {
            "section": "header",
            "title": "简报头",
            "content": (
                "内部资料\n"
                "注意保管\n\n"
                "2026届毕业生就业工作简报\n"
                f"第{issue_no}期\n\n"
                f"学生服务中心（学生就业指导中心）        {report_date}"
            ),
        },
        {
            "section": "editor_note",
            "title": "编者按",
            "content": (
                "编者按：为便于学校领导了解就业工作形势和进展，加强对就业工作的指导、调度，"
                "学生服务中心（学生就业指导中心）定期编制就业工作简报，报告2026届毕业生就业工作相关情况。"
            ),
        },
        {
            "section": "progress",
            "title": "一、2026届毕业生就业工作进展情况",
            "content": (
                "1.毕业生去向落实情况\n"
                f"学校2026届纳入统计毕业生共{total}人，截至{report_date}，已落实{implemented}人，"
                f"待落实{unimplemented}人，整体毕业去向落实率{rate}。"
                f"{degree_text}。各学院（部）2026届毕业生去向落实具体情况详见附件。\n\n"
                "2.学院推进情况\n"
                f"从学院落实情况看，当前落实率较高的学院包括：{high_text}。"
                f"未落实人数较多、需重点跟进的学院包括：{low_text}。建议相关学院进一步摸清未落实学生求职、升学、出国及暂不就业等具体状态，分类建立工作台账。"
            ),
        },
        {
            "section": "suggestions",
            "title": "二、风险提示与工作建议",
            "content": (
                "1.强化数据核查，提升就业数据准确性。建议各学院持续核对毕业去向、学历层次、学院归属等基础字段，及时处理未登记、待就业等状态，避免因信息滞后影响整体研判。\n\n"
                "2.聚焦重点群体，开展分类指导帮扶。对未落实毕业生按照求职中、拟升学、拟出国、暂不就业等类别细化台账，结合学生实际需求提供岗位推荐、简历修改、面试辅导和政策咨询服务。\n\n"
                "3.压实学院责任，推动就业工作闭环。对未落实人数较多或落实率相对偏低的学院，建议开展专项调度，明确时间表、责任人和跟进措施，持续提升毕业去向落实质效。"
            ),
        },
        {
            "section": "distribution",
            "title": "报送范围与附件",
            "content": (
                "报：校领导、总会计师、党委常委、校长助理\n"
                "送：相关机关职能部门；各学部、学院\n\n"
                f"附件：{BRIEF_ATTACHMENT_TITLE}"
            ),
        },
    ]


def render_brief_sections(sections: List[Dict[str, str]]) -> str:
    return "\n\n".join(section["content"] for section in sections) + "\n"


def brief_quality_severity(check: str, status: str) -> str:
    if status == "pass":
        return "info"
    if check in {"数字一致性", "虚构同比检查"}:
        return "high"
    if check == "附件完整性":
        return "medium"
    return "info"


def build_brief_quality_check(
    check: str,
    target: str,
    status: str,
    message: str,
    traced_value: str = "",
) -> Dict[str, Any]:
    return {
        "check": check,
        "target": target,
        "status": status,
        "message": message,
        "severity": brief_quality_severity(check, status),
        "traced_value": traced_value,
        "agent": BRIEF_REVIEW_AGENT_NAME,
    }


def build_brief_review_summary(quality_checks: List[Dict[str, Any]]) -> Dict[str, Any]:
    checked = len(quality_checks)
    passed = sum(1 for item in quality_checks if item.get("status") == "pass")
    failed = sum(1 for item in quality_checks if item.get("status") == "fail")
    needs_revision = failed > 0

    if needs_revision:
        high_failed = sum(
            1 for item in quality_checks
            if item.get("status") == "fail" and item.get("severity") == "high"
        )
        medium_failed = sum(
            1 for item in quality_checks
            if item.get("status") == "fail" and item.get("severity") == "medium"
        )
        risk_parts = []
        if high_failed:
            risk_parts.append(f"{high_failed}项高风险")
        if medium_failed:
            risk_parts.append(f"{medium_failed}项中风险")
        risk_text = f"（{'、'.join(risk_parts)}）" if risk_parts else ""
        verdict = (
            f"已追溯校验{checked}项关键数字与发布要件，"
            f"发现{failed}项需修订{risk_text}，发布前需修正。"
        )
    else:
        verdict = f"已追溯校验{checked}项关键数字，全部一致，未发现无依据同比表述。"

    return {
        "checked": checked,
        "passed": passed,
        "failed": failed,
        "needs_revision": needs_revision,
        "verdict": verdict,
    }


def check_brief_quality_against_fragments(
    brief_text: str,
    expected_fragments: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """对任意简报文本做无状态复核（数字一致性 / 虚构同比 / 附件完整性）。

    仅依据传入的 brief_text 与 expected_fragments 进行校验，不读取任何统计状态，
    返回与 check_brief_quality 同构的 quality_checks 列表。
    """

    checks: List[Dict[str, Any]] = []

    for item in expected_fragments or []:
        name = item.get("target", "")
        fragment = item.get("fragment", "")
        passed = bool(fragment) and fragment in brief_text
        checks.append(
            build_brief_quality_check(
                "数字一致性",
                name,
                "pass" if passed else "fail",
                "关键数字已在简报中出现。" if passed else f"未找到可追溯数字：{fragment}",
                traced_value=f"{name}={item.get('value', fragment)}（期望片段：{fragment}）",
            )
        )

    found_forbidden = [term for term in FORBIDDEN_BASELINE_TERMS if term in brief_text]
    checks.append(
        build_brief_quality_check(
            "虚构同比检查",
            "同比/去年同期/增长下降",
            "fail" if found_forbidden else "pass",
            (
                f"发现未提供依据的对比词：{', '.join(found_forbidden)}。"
                if found_forbidden
                else "未发现未提供依据的同比或增长下降表述。"
            ),
        )
    )

    has_attachment = "附件：" in brief_text and BRIEF_ATTACHMENT_TITLE in brief_text
    checks.append(
        build_brief_quality_check(
            "附件完整性",
            "学院签约进展表",
            "pass" if has_attachment else "fail",
            "已包含附件说明。" if has_attachment else f"缺少附件说明：{BRIEF_ATTACHMENT_TITLE}。",
        )
    )
    return checks


def check_brief_quality(
    brief_text: str,
    stat: Dict[str, Any],
    final_summary_report: Optional[pd.DataFrame] = None,
) -> List[Dict[str, Any]]:
    expected_fragments = build_brief_expected_fragments(stat, final_summary_report)
    return check_brief_quality_against_fragments(brief_text, expected_fragments)


def build_employment_brief_package(
    stat: Dict[str, Any],
    final_summary_report: pd.DataFrame,
    issue_no: Optional[str] = None,
    report_date: Optional[str] = None,
) -> Dict[str, Any]:
    sections = build_brief_sections(stat, final_summary_report, issue_no, report_date)
    brief_text = render_brief_sections(sections)
    quality_checks = check_brief_quality(brief_text, stat, final_summary_report)
    return {
        "template_name": BRIEF_TEMPLATE_NAME,
        "brief_text": brief_text,
        "sections": sections,
        "quality_checks": quality_checks,
        "review_summary": build_brief_review_summary(quality_checks),
        "data_sources": [
            "overall_summary",
            "final_summary_report",
            "college_summary",
            "unimplemented_summary",
        ],
    }


def build_employment_brief_text(
    stat: Dict[str, Any],
    final_summary_report: pd.DataFrame,
    issue_no: Optional[str] = None,
    report_date: Optional[str] = None
) -> str:
    return build_employment_brief_package(
        stat,
        final_summary_report,
        issue_no=issue_no,
        report_date=report_date,
    )["brief_text"]


def build_brief_llm_prompt(
    brief_text: str,
    stat: Dict[str, Any],
    quality_checks: Optional[List[Dict[str, Any]]] = None,
) -> str:
    return build_brief_polish_prompt(brief_text, stat, quality_checks)
