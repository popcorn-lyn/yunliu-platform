"""Employment Excel normalization, statistics, and workbook styling."""

from datetime import datetime
from typing import Any, Dict, List, Optional

import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .security import redact_dataframe


FIELD_ALIASES = {
    "学院名称": [
        "学院名称",
        "学院",
        "学院简称",
        "院系",
        "院系名称",
        "培养单位",
        "单位名称",
        "所在学院",
    ],
    "学历": [
        "学历",
        "学历层次",
        "培养层次",
        "层次",
        "学生层次",
    ],
    "毕业去向简称": [
        "毕业去向简称",
        "毕业去向",
        "去向简称",
        "就业去向",
        "就业去向简称",
        "毕业去向代码名称",
        "毕业去向名称",
        "去向落实情况",
    ],
}

def classify_destination(value: Any) -> str:
    """
    将“毕业去向简称”归并为五类：
    就业 / 升学 / 出国出境 / 待就业 / 未登记

    统计口径：
    - 就业、升学、出国出境：计入去向落实
    - 待就业、未登记：不计入去向落实
    """

    if pd.isna(value):
        return "未登记"

    text = str(value).strip()

    if text == "":
        return "未登记"

    normalized_text = text.lower()

    # 明确未登记；"无"/"空" 只做精确匹配，避免误伤"无就业意愿""空白三方已就业"等业务状态。
    if text in {"无", "空"} or normalized_text in {"none", "nan"}:
        return "未登记"
    if any(k in text for k in ["未登记", "未填报"]):
        return "未登记"

    # 出国出境：优先判断，避免“境外升学”被归入升学
    if any(k in text for k in [
        "出国",
        "出境",
        "留学",
        "境外",
        "国外",
        "港澳台",
        "赴港",
        "赴澳",
        "赴台",
        "境外升学",
        "国外升学"
    ]):
        return "出国出境"

    # 升学
    if any(k in text for k in [
        "升学",
        "研究生",
        "考研",
        "保研",
        "硕士",
        "博士",
        "录取研究生",
        "第二学士学位",
        "专升本",
        "攻读"
    ]):
        return "升学"

    # 待就业 / 未落实
    if any(k in text for k in [
        "待就业",
        "暂无就业",
        "无就业",
        "求职中",
        "拟就业",
        "未就业",
        "暂不就业",
        "待定",
        "正在求职",
        "暂未落实",
        "未落实"
    ]):
        return "待就业"

    # 就业
    if any(k in text for k in [
        "就业",
        "签就业协议",
        "就业协议",
        "签劳动合同",
        "劳动合同",
        "其他录用形式",
        "单位就业",
        "灵活就业",
        "自由职业",
        "自主创业",
        "科研助理",
        "应征义务兵",
        "应征入伍",
        "入伍",
        "国家基层项目",
        "地方基层项目",
        "基层项目",
        "西部计划",
        "三支一扶",
        "选调生",
        "公务员",
        "事业单位",
        "企业",
        "录用"
    ]):
        return "就业"

    # 兜底：无法识别的不要计入落实，防止落实率虚高
    return "未登记"


# =========================================================
# 4. 学历字段标准化
# =========================================================

def normalize_degree(value: Any) -> str:
    """
    统一学历字段，避免生成重复列：
    本科、本科生毕业、本科毕业生、本科生
    硕士、硕士生毕业、硕士毕业生、硕士研究生
    博士、博士生毕业、博士毕业生、博士研究生

    最终统一为：
    本科 / 硕士 / 博士 / 专科 / 未知学历 / 其他原值
    """

    if pd.isna(value):
        return "未知学历"

    text = str(value).strip()

    if text == "":
        return "未知学历"

    text = (
        text.replace(" ", "")
        .replace("　", "")
        .replace("\n", "")
        .replace("\r", "")
        .replace("\t", "")
    )

    # 博士优先，避免博士研究生被误判
    if (
        "博士" in text
        or text in [
            "博",
            "博士生",
            "博士毕业",
            "博士生毕业",
            "博士毕业生",
            "博士研究生"
        ]
    ):
        return "博士"

    # 硕士
    if (
        "硕士" in text
        or text in [
            "硕",
            "硕士生",
            "硕士毕业",
            "硕士生毕业",
            "硕士毕业生",
            "硕士研究生"
        ]
    ):
        return "硕士"

    # 本科
    if (
        "本科" in text
        or text in [
            "本",
            "本科生",
            "本科毕业",
            "本科生毕业",
            "本科毕业生"
        ]
    ):
        return "本科"

    # 专科 / 高职
    if "专科" in text or "高职" in text:
        return "专科"

    return text


# =========================================================
# 5. 字段名自动识别
# =========================================================

def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    自动识别并标准化字段名。
    最终必须得到：
    学院名称、学历、毕业去向简称
    """

    df = df.copy()

    # 清理列名
    df.columns = [
        str(c).strip().replace("\n", "").replace("\r", "")
        for c in df.columns
    ]

    def find_column(possible_names: List[str]) -> Optional[str]:
        for name in possible_names:
            if name in df.columns:
                return name
        return None

    college_col = find_column(FIELD_ALIASES["学院名称"])
    degree_col = find_column(FIELD_ALIASES["学历"])
    destination_col = find_column(FIELD_ALIASES["毕业去向简称"])

    column_map = {}

    if college_col:
        column_map[college_col] = "学院名称"
    if degree_col:
        column_map[degree_col] = "学历"
    if destination_col:
        column_map[destination_col] = "毕业去向简称"

    df = df.rename(columns=column_map)

    required_columns = ["学院名称", "学历", "毕业去向简称"]
    missing_columns = [col for col in required_columns if col not in df.columns]

    if missing_columns:
        raise ValueError(
            "Excel 缺少必要字段：{}。当前识别到的字段有：{}。请确认表头是否包含“学院名称 / 学历 / 毕业去向简称”或等价字段。".format(
                missing_columns,
                list(df.columns)
            )
        )

    return df


# =========================================================
# 6. 基础数据清洗
# =========================================================

def prepare_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """
    清洗并补充统计字段：
    学院名称、学历、毕业去向简称、去向分类、是否落实
    """

    df = normalize_columns(df)

    df = df.copy()

    df["学院名称"] = df["学院名称"].fillna("未知学院").astype(str).str.strip()

    # 关键修改：统一学历字段，避免“本科 / 本科生毕业”等重复生成列
    df["学历"] = df["学历"].apply(normalize_degree)

    df["毕业去向简称"] = df["毕业去向简称"].fillna("").astype(str).str.strip()

    # 去除完全空白行
    df = df[
        ~(
            (df["学院名称"] == "") &
            (df["学历"] == "") &
            (df["毕业去向简称"] == "")
        )
    ].copy()

    df["学院名称"] = df["学院名称"].replace("", "未知学院")
    df["学历"] = df["学历"].replace("", "未知学历")

    df["去向分类"] = df["毕业去向简称"].apply(classify_destination)
    df["是否落实"] = df["去向分类"].isin(["就业", "升学", "出国出境"])

    return df


# =========================================================
# 7. 核心统计函数
# =========================================================

def build_statistics(df: pd.DataFrame) -> Dict[str, Any]:
    """
    构建各类统计表。
    """

    original_rows = len(df)
    df = prepare_dataframe(df)
    included_rows = len(df)

    category_cols = ["就业", "升学", "出国出境", "待就业", "未登记"]

    # -----------------------------------------------------
    # 7.1 学院 × 学历 × 五类去向统计
    # -----------------------------------------------------
    college_degree_summary = pd.pivot_table(
        df,
        index=["学院名称", "学历"],
        columns="去向分类",
        values="毕业去向简称",
        aggfunc="count",
        fill_value=0
    ).reset_index()

    for col in category_cols:
        if col not in college_degree_summary.columns:
            college_degree_summary[col] = 0

    college_degree_summary["小计"] = college_degree_summary[category_cols].sum(axis=1)
    college_degree_summary["去向落实人数"] = college_degree_summary[["就业", "升学", "出国出境"]].sum(axis=1)
    college_degree_summary["未落实人数"] = college_degree_summary[["待就业", "未登记"]].sum(axis=1)
    college_degree_summary["去向落实率"] = college_degree_summary.apply(
        lambda x: f"{x['去向落实人数'] / x['小计']:.2%}" if x["小计"] else "0.00%",
        axis=1
    )

    college_degree_summary = college_degree_summary[
        [
            "学院名称",
            "学历",
            "就业",
            "升学",
            "出国出境",
            "待就业",
            "未登记",
            "小计",
            "去向落实人数",
            "未落实人数",
            "去向落实率"
        ]
    ]

    # -----------------------------------------------------
    # 7.2 学历汇总
    # -----------------------------------------------------
    degree_summary = pd.pivot_table(
        df,
        index=["学历"],
        columns="去向分类",
        values="毕业去向简称",
        aggfunc="count",
        fill_value=0
    ).reset_index()

    for col in category_cols:
        if col not in degree_summary.columns:
            degree_summary[col] = 0

    degree_summary["小计"] = degree_summary[category_cols].sum(axis=1)
    degree_summary["去向落实人数"] = degree_summary[["就业", "升学", "出国出境"]].sum(axis=1)
    degree_summary["未落实人数"] = degree_summary[["待就业", "未登记"]].sum(axis=1)
    degree_summary["去向落实率"] = degree_summary.apply(
        lambda x: f"{x['去向落实人数'] / x['小计']:.2%}" if x["小计"] else "0.00%",
        axis=1
    )

    degree_summary = degree_summary[
        [
            "学历",
            "就业",
            "升学",
            "出国出境",
            "待就业",
            "未登记",
            "小计",
            "去向落实人数",
            "未落实人数",
            "去向落实率"
        ]
    ]

    # -----------------------------------------------------
    # 7.3 学院汇总
    # -----------------------------------------------------
    college_summary = pd.pivot_table(
        df,
        index=["学院名称"],
        columns="去向分类",
        values="毕业去向简称",
        aggfunc="count",
        fill_value=0
    ).reset_index()

    for col in category_cols:
        if col not in college_summary.columns:
            college_summary[col] = 0

    college_summary["小计"] = college_summary[category_cols].sum(axis=1)
    college_summary["去向落实人数"] = college_summary[["就业", "升学", "出国出境"]].sum(axis=1)
    college_summary["未落实人数"] = college_summary[["待就业", "未登记"]].sum(axis=1)
    college_summary["去向落实率"] = college_summary.apply(
        lambda x: f"{x['去向落实人数'] / x['小计']:.2%}" if x["小计"] else "0.00%",
        axis=1
    )

    college_summary = college_summary[
        [
            "学院名称",
            "就业",
            "升学",
            "出国出境",
            "待就业",
            "未登记",
            "小计",
            "去向落实人数",
            "未落实人数",
            "去向落实率"
        ]
    ]

    # -----------------------------------------------------
    # 7.4 未落实提醒
    # -----------------------------------------------------
    unimplemented_summary = college_summary.sort_values(
        by=["未落实人数", "小计"],
        ascending=[False, False]
    ).reset_index(drop=True)

    # -----------------------------------------------------
    # 7.5 原始明细
    # -----------------------------------------------------
    detail = df.copy()
    detail["是否落实"] = detail["是否落实"].map({True: "是", False: "否"})

    # -----------------------------------------------------
    # 7.6 总体汇总
    # -----------------------------------------------------
    employed_count = int((df["去向分类"] == "就业").sum())
    further_study_count = int((df["去向分类"] == "升学").sum())
    abroad_count = int((df["去向分类"] == "出国出境").sum())
    waiting_count = int((df["去向分类"] == "待就业").sum())
    unregistered_count = int((df["去向分类"] == "未登记").sum())

    total_count = int(
        employed_count
        + further_study_count
        + abroad_count
        + waiting_count
        + unregistered_count
    )

    implemented_count = int(employed_count + further_study_count + abroad_count)
    unimplemented_count = int(waiting_count + unregistered_count)

    implementation_rate = f"{implemented_count / total_count:.2%}" if total_count else "0.00%"

    overall_summary = pd.DataFrame(
        [
            ["原始数据行数", original_rows],
            ["纳入统计行数", included_rows],
            ["学院数量", int(df["学院名称"].nunique())],
            ["学历类别数量", int(df["学历"].nunique())],
            ["毕业生总数", total_count],
            ["就业人数", employed_count],
            ["升学人数", further_study_count],
            ["出国出境人数", abroad_count],
            ["待就业人数", waiting_count],
            ["未登记人数", unregistered_count],
            ["去向落实人数", implemented_count],
            ["未落实人数", unimplemented_count],
            ["去向落实率", implementation_rate],
            ["生成时间", datetime.now().strftime("%Y-%m-%d %H:%M:%S")],
        ],
        columns=["指标", "数值"]
    )

    return {
        "original_rows": original_rows,
        "included_rows": included_rows,
        "college_count": int(df["学院名称"].nunique()),
        "degree_count": int(df["学历"].nunique()),
        "total_count": total_count,
        "employed_count": employed_count,
        "further_study_count": further_study_count,
        "abroad_count": abroad_count,
        "waiting_count": waiting_count,
        "unregistered_count": unregistered_count,
        "implemented_count": implemented_count,
        "unimplemented_count": unimplemented_count,
        "implementation_rate": implementation_rate,
        "overall_summary": overall_summary,
        "college_degree_summary": college_degree_summary,
        "degree_summary": degree_summary,
        "college_summary": college_summary,
        "unimplemented_summary": unimplemented_summary,
        "detail": detail,
    }


# =========================================================
# 8. 最终汇总报表：学院 × 学历 × 人数/落实人数/落实率
# =========================================================

def build_final_summary_report(df: pd.DataFrame) -> pd.DataFrame:
    """
    生成最终正式报表：
    各学院 × 本科/硕士/博士/总计 × 人数/落实人数/落实率

    注意：
    最终主表固定只显示本科、硕士、博士。
    其他学历统一归入“其他学历”，避免总计人数遗漏专科或其他层次。
    """

    df = prepare_dataframe(df)

    # 最终主表固定显示这三类
    final_degree_order = ["本科", "硕士", "博士"]

    fixed_columns = [
        "学院名称",
        "本科人数", "本科落实人数", "本科落实率",
        "硕士人数", "硕士落实人数", "硕士落实率",
        "博士人数", "博士落实人数", "博士落实率",
        "其他学历人数", "其他学历落实人数", "其他学历落实率",
        "总计人数", "总计落实人数", "总计落实率"
    ]

    colleges = sorted(df["学院名称"].dropna().unique())

    rows = []

    for college in colleges:
        row = {"学院名称": college}
        college_df = df[df["学院名称"] == college]

        total_count = 0
        total_implemented = 0

        for degree in final_degree_order:
            sub_df = college_df[college_df["学历"] == degree]

            count = int(len(sub_df))
            implemented = int(sub_df["是否落实"].sum())
            rate = f"{implemented / count:.2%}" if count else "0.00%"

            row[f"{degree}人数"] = count
            row[f"{degree}落实人数"] = implemented
            row[f"{degree}落实率"] = rate

            total_count += count
            total_implemented += implemented

        other_df = college_df[~college_df["学历"].isin(final_degree_order)]
        other_count = int(len(other_df))
        other_implemented = int(other_df["是否落实"].sum())
        row["其他学历人数"] = other_count
        row["其他学历落实人数"] = other_implemented
        row["其他学历落实率"] = f"{other_implemented / other_count:.2%}" if other_count else "0.00%"

        total_count += other_count
        total_implemented += other_implemented

        row["总计人数"] = total_count
        row["总计落实人数"] = total_implemented
        row["总计落实率"] = f"{total_implemented / total_count:.2%}" if total_count else "0.00%"

        rows.append(row)

    report_df = pd.DataFrame(rows)

    if report_df.empty:
        return pd.DataFrame(columns=fixed_columns)

    # 合计行
    total_row = {"学院名称": "合计"}

    for degree in final_degree_order:
        count_col = f"{degree}人数"
        implemented_col = f"{degree}落实人数"
        rate_col = f"{degree}落实率"

        total_count = int(report_df[count_col].sum())
        total_implemented = int(report_df[implemented_col].sum())

        total_row[count_col] = total_count
        total_row[implemented_col] = total_implemented
        total_row[rate_col] = f"{total_implemented / total_count:.2%}" if total_count else "0.00%"

    other_count = int(report_df["其他学历人数"].sum())
    other_implemented = int(report_df["其他学历落实人数"].sum())
    total_row["其他学历人数"] = other_count
    total_row["其他学历落实人数"] = other_implemented
    total_row["其他学历落实率"] = f"{other_implemented / other_count:.2%}" if other_count else "0.00%"

    total_count = int(report_df["总计人数"].sum())
    total_implemented = int(report_df["总计落实人数"].sum())

    total_row["总计人数"] = total_count
    total_row["总计落实人数"] = total_implemented
    total_row["总计落实率"] = f"{total_implemented / total_count:.2%}" if total_count else "0.00%"

    report_df = pd.concat([report_df, pd.DataFrame([total_row])], ignore_index=True)

    # 强制固定列顺序，避免出现额外学历列
    report_df = report_df[fixed_columns]

    return report_df


# =========================================================
# 9. 学院学历去向统计：学院 × 学历 × 五类去向
# =========================================================

def build_college_degree_destination_report(df: pd.DataFrame) -> pd.DataFrame:
    """
    生成学院 × 学历 × 五类毕业去向统计表：
    就业 / 升学 / 出国出境 / 待就业 / 未登记
    """

    df = prepare_dataframe(df)

    category_cols = ["就业", "升学", "出国出境", "待就业", "未登记"]

    pivot = pd.pivot_table(
        df,
        index=["学院名称", "学历"],
        columns="去向分类",
        values="毕业去向简称",
        aggfunc="count",
        fill_value=0
    ).reset_index()

    for col in category_cols:
        if col not in pivot.columns:
            pivot[col] = 0

    pivot["小计"] = pivot[category_cols].sum(axis=1)
    pivot["落实人数"] = pivot[["就业", "升学", "出国出境"]].sum(axis=1)
    pivot["未落实人数"] = pivot[["待就业", "未登记"]].sum(axis=1)
    pivot["落实率"] = pivot.apply(
        lambda x: f"{x['落实人数'] / x['小计']:.2%}" if x["小计"] else "0.00%",
        axis=1
    )

    pivot = pivot[
        [
            "学院名称",
            "学历",
            "就业",
            "升学",
            "出国出境",
            "待就业",
            "未登记",
            "小计",
            "落实人数",
            "未落实人数",
            "落实率"
        ]
    ]

    return pivot


def build_detail_export(detail: pd.DataFrame, include_raw_detail: bool = False) -> pd.DataFrame:
    if include_raw_detail:
        return detail.copy()

    minimal_columns = [
        "学院名称",
        "学历",
        "毕业去向简称",
        "去向分类",
        "是否落实",
    ]
    return redact_dataframe(detail, allowed_columns=minimal_columns)


# =========================================================
# 10. Excel 美化
# =========================================================

def beautify_excel(file_path: str):
    wb = load_workbook(file_path)

    header_fill = PatternFill("solid", fgColor="D9EAF7")
    total_fill = PatternFill("solid", fgColor="FFF2CC")
    header_font = Font(color="000000", bold=True)
    normal_font = Font(color="000000")
    bold_font = Font(color="000000", bold=True)

    center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    left = Alignment(horizontal="left", vertical="center", wrap_text=True)

    thin = Side(style="thin", color="000000")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for ws in wb.worksheets:
        ws.freeze_panes = "B2"

        # 全表基础样式
        for row in ws.iter_rows():
            for cell in row:
                cell.font = normal_font
                cell.alignment = center
                cell.border = border

        # 表头样式
        if ws.max_row >= 1:
            for cell in ws[1]:
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = center
                cell.border = border

        # 第一列左对齐
        for row in ws.iter_rows():
            if len(row) > 0:
                row[0].alignment = left

        # 合计行 / 总计行高亮
        for row in ws.iter_rows():
            first_cell_value = str(row[0].value) if row[0].value is not None else ""
            if first_cell_value in ["合计", "总计"]:
                for cell in row:
                    cell.fill = total_fill
                    cell.font = bold_font
                    cell.border = border

        # 自动筛选
        if ws.max_row >= 1 and ws.max_column >= 1:
            ws.auto_filter.ref = ws.dimensions

        # 自动列宽
        for col in ws.columns:
            max_length = 0
            col_letter = get_column_letter(col[0].column)

            for cell in col:
                value = "" if cell.value is None else str(cell.value)
                max_length = max(max_length, len(value))

            ws.column_dimensions[col_letter].width = min(max_length + 4, 32)

        # 行高
        for row_idx in range(1, ws.max_row + 1):
            ws.row_dimensions[row_idx].height = 24

    wb.save(file_path)
