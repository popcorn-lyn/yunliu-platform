"""Employment brief generation helpers."""

from datetime import datetime
from typing import Any, Dict, Optional

import pandas as pd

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


def build_employment_brief_text(
    stat: Dict[str, Any],
    final_summary_report: pd.DataFrame,
    issue_no: Optional[str] = None,
    report_date: Optional[str] = None
) -> str:
    issue_no = issue_no or datetime.now().strftime("%y%m")
    report_date = report_date or datetime.now().strftime("%Y年%m月%d日")

    total = stat["total_count"]
    implemented = stat["implemented_count"]
    unimplemented = stat["unimplemented_count"]
    rate = stat["implementation_rate"]

    total_row = final_summary_report[final_summary_report["学院名称"] == "合计"]
    total_row = total_row.iloc[0] if not total_row.empty else pd.Series(dtype=object)

    degree_sentences = []
    for degree in ["本科", "硕士", "博士"]:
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
    )
    low_text = "、".join(
        f"{row['学院名称']}（未落实{int(row['未落实人数'])}人，落实率{row['去向落实率']}）"
        for _, row in low_colleges.iterrows()
    )

    degree_text = "；".join(degree_sentences) if degree_sentences else "分学历数据详见附件"

    return (
        "内部资料\n"
        "注意保管\n\n"
        f"2026届毕业生就业工作简报\n"
        f"第{issue_no}期\n\n"
        f"学生服务中心（学生就业指导中心）        {report_date}\n\n"
        "编者按：为便于学校领导了解就业工作形势和进展，加强对就业工作的指导、调度，"
        "学生服务中心（学生就业指导中心）定期编制就业工作简报，报告2026届毕业生就业工作相关情况。\n\n"
        "一、2026届毕业生就业工作进展情况\n\n"
        "1.毕业生去向落实情况\n"
        f"学校2026届纳入统计毕业生共{total}人，截至{report_date}，已落实{implemented}人，"
        f"待落实{unimplemented}人，整体毕业去向落实率{rate}。"
        f"{degree_text}。各学院（部）2026届毕业生去向落实具体情况详见附件。\n\n"
        "2.学院推进情况\n"
        f"从学院落实情况看，当前落实率较高的学院包括：{high_text}。"
        f"未落实人数较多、需重点跟进的学院包括：{low_text}。建议相关学院进一步摸清未落实学生求职、升学、出国及暂不就业等具体状态，分类建立工作台账。\n\n"
        "二、风险提示与工作建议\n\n"
        "1.强化数据核查，提升就业数据准确性。建议各学院持续核对毕业去向、学历层次、学院归属等基础字段，及时处理未登记、待就业等状态，避免因信息滞后影响整体研判。\n\n"
        "2.聚焦重点群体，开展分类指导帮扶。对未落实毕业生按照求职中、拟升学、拟出国、暂不就业等类别细化台账，结合学生实际需求提供岗位推荐、简历修改、面试辅导和政策咨询。\n\n"
        "3.压实学院责任，推动就业工作闭环。对未落实人数较多或落实率相对偏低的学院，建议开展专项调度，明确时间表、责任人和跟进措施，持续提升毕业去向落实质效。\n\n"
        "报：校领导、总会计师、党委常委、校长助理\n"
        "送：相关机关职能部门；各学部、学院\n\n"
        "附件：各学院（部）2026届毕业生签约进展表\n"
    )


def build_brief_llm_prompt(brief_text: str, stat: Dict[str, Any]) -> str:
    return (
        "你是高校学生服务中心就业简报撰写助手。请依据下方统计数据和简报初稿进行润色，"
        "保持正式、稳健、客观的校内简报文风，不改变任何统计数字，不虚构去年同期数据、招聘场次或领导活动。"
        "如需补充内容，请用“建议补充：”标注，便于老师人工确认。\n\n"
        f"统计口径：毕业生总数{stat['total_count']}人，已落实{stat['implemented_count']}人，"
        f"未落实{stat['unimplemented_count']}人，落实率{stat['implementation_rate']}。\n\n"
        f"简报初稿：\n{brief_text}"
    )
