"""Data quality checks and anomaly detection for employment Excel data."""

from __future__ import annotations

from typing import Any, Dict, List

import pandas as pd

from .employment import classify_destination, prepare_dataframe
from .security import escape_spreadsheet_formula_value


QUALITY_REPORT_COLUMNS = [
    "issue_type",
    "severity",
    "row_number",
    "field",
    "value",
    "message",
    "suggestion",
]

ABNORMAL_DATA_COLUMNS = [
    "anomaly_type",
    "severity",
    "dimension",
    "metric",
    "value",
    "threshold",
    "message",
    "suggestion",
]

CHART_DATA_COLUMNS = [
    "chart_name",
    "category",
    "series",
    "value",
    "value_display",
    "sort_order",
]

METHODOLOGY_COLUMNS = ["section", "item", "description"]

KNOWN_DEGREES = {"本科", "硕士", "博士", "专科"}
IMPLEMENTED_CATEGORIES = {"就业", "升学", "出国出境"}
EXPLICIT_UNREGISTERED_VALUES = {"无", "空", "None", "nan"}
EXPLICIT_UNREGISTERED_KEYWORDS = ["未登记", "未填报"]
RELIABLE_DUPLICATE_KEYS = (
    "学号",
    "学生学号",
    "身份证号",
    "身份证",
    "证件号",
    "手机号",
    "联系电话",
    "邮箱",
)


def analyze_data_quality(df: pd.DataFrame, top_n: int = 5) -> Dict[str, Any]:
    """Return quality score, issue report, anomalies, chart data, and methodology."""

    prepared = _prepare_with_source(df)
    report = build_data_quality_report(df)
    abnormal_data = detect_abnormal_data(prepared, top_n=top_n)
    chart_data = build_chart_data(prepared, top_n=top_n)
    methodology = build_methodology()
    score = calculate_data_quality_score(report, len(prepared))
    warnings = build_warnings(report, abnormal_data, score)

    return {
        "data_quality_score": score,
        "warnings": warnings,
        "data_quality_report": report,
        "abnormal_data": abnormal_data,
        "chart_data": chart_data,
        "methodology": methodology,
    }


def build_data_quality_report(df: pd.DataFrame) -> pd.DataFrame:
    """Build row-level data quality issues for the employment source data."""

    prepared = _prepare_with_source(df)
    rows: List[Dict[str, Any]] = []

    for _, row in prepared.iterrows():
        row_number = int(row["_row_number"])
        college = str(row["学院名称"]).strip()
        degree = str(row["学历"]).strip()
        raw_destination = row["_raw_destination"]
        destination_text = "" if pd.isna(raw_destination) else str(raw_destination).strip()

        if _is_unknown_college(college):
            rows.append(
                _quality_row(
                    "未知学院",
                    "high",
                    row_number,
                    "学院名称",
                    college,
                    "学院字段为空或无法归属到明确学院。",
                    "请补全学院名称，或在字段识别配置中增加学院映射规则。",
                )
            )

        if _is_unknown_degree(degree):
            rows.append(
                _quality_row(
                    "未知学历",
                    "medium",
                    row_number,
                    "学历",
                    degree,
                    "学历字段为空、未知，或不在当前标准学历口径内。",
                    "请核对学历层次，并统一为本科、硕士、博士或专科等标准值。",
                )
            )

        if destination_text == "":
            rows.append(
                _quality_row(
                    "空毕业去向",
                    "high",
                    row_number,
                    "毕业去向简称",
                    destination_text,
                    "毕业去向为空，当前按未登记处理。",
                    "请补充毕业去向，或确认该学生确为未登记。",
                )
            )
        elif _is_unrecognized_destination(destination_text):
            rows.append(
                _quality_row(
                    "无法识别去向",
                    "medium",
                    row_number,
                    "毕业去向简称",
                    destination_text,
                    "毕业去向未命中现有分类规则，当前按未登记处理。",
                    "请确认是否需要新增去向关键词，或人工修正该去向。",
                )
            )

        for field in [column for column in prepared.columns if not str(column).startswith("_")]:
            value = row.get(field)
            if _has_formula_injection_risk(value):
                rows.append(
                    _quality_row(
                        "公式注入风险",
                        "high",
                        row_number,
                        field,
                        "[已隐藏]",
                        "单元格内容以 =、+、- 或 @ 开头，导出 Excel 时可能被解析为公式。",
                        "系统导出时会自动转义；建议源数据中避免填写公式型文本。",
                    )
                )

    duplicate_mask = _duplicate_mask(prepared)
    for _, row in prepared[duplicate_mask].iterrows():
        rows.append(
            _quality_row(
                "重复记录",
                "high",
                int(row["_row_number"]),
                "整行",
                _duplicate_value(row),
                "检测到与其他行高度一致的重复记录。",
                "请按学号或关键字段核查是否重复导入，保留唯一有效记录。",
            )
        )

    if not rows:
        return pd.DataFrame(columns=QUALITY_REPORT_COLUMNS)

    return pd.DataFrame(rows, columns=QUALITY_REPORT_COLUMNS).sort_values(
        by=["row_number", "issue_type"], kind="stable"
    ).reset_index(drop=True)


def detect_abnormal_data(
    prepared_df: pd.DataFrame,
    top_n: int = 5,
    low_rate_threshold: float = 0.30,
    high_unimplemented_threshold: int = 3,
    degree_concentration_threshold: float = 0.30,
) -> pd.DataFrame:
    """Detect aggregate anomalies from a prepared or raw employment dataframe."""

    df = _ensure_prepared(prepared_df)
    rows: List[Dict[str, Any]] = []

    if df.empty:
        return pd.DataFrame(columns=ABNORMAL_DATA_COLUMNS)

    college_summary = (
        df.groupby("学院名称", dropna=False)
        .agg(
            total_count=("学院名称", "size"),
            implemented_count=("是否落实", "sum"),
            unimplemented_count=("是否落实", lambda s: int((~s).sum())),
        )
        .reset_index()
    )
    college_summary["implementation_rate"] = (
        college_summary["implemented_count"] / college_summary["total_count"]
    )

    for _, row in college_summary.iterrows():
        college = str(row["学院名称"])
        rate = float(row["implementation_rate"])
        total = int(row["total_count"])
        unimplemented = int(row["unimplemented_count"])

        if total >= 2 and rate < low_rate_threshold:
            rows.append(
                _abnormal_row(
                    "学院落实率极低",
                    "high",
                    college,
                    "去向落实率",
                    round(rate, 4),
                    f"< {low_rate_threshold:.0%}",
                    f"{college} 去向落实率为 {rate:.2%}，明显低于预警阈值。",
                    "建议优先联系学院核查待就业和未登记学生状态。",
                )
            )

        if unimplemented >= high_unimplemented_threshold:
            rows.append(
                _abnormal_row(
                    "未落实人数较高",
                    "medium",
                    college,
                    "未落实人数",
                    unimplemented,
                    f">= {high_unimplemented_threshold}",
                    f"{college} 未落实人数为 {unimplemented} 人。",
                    "建议按学院生成跟进清单，分批核查未落实原因。",
                )
            )

        if _is_unknown_college(college):
            rows.append(
                _abnormal_row(
                    "未知学院",
                    "high",
                    college,
                    "记录数",
                    total,
                    "> 0",
                    f"存在 {total} 条记录无法归属到明确学院。",
                    "建议先修正学院字段，否则学院排名和跟进责任会失真。",
                )
            )

    df = df.copy()
    df["_degree_is_other_or_unknown"] = ~df["学历"].isin(KNOWN_DEGREES)
    degree_focus = (
        df.groupby("学院名称", dropna=False)
        .agg(
            total_count=("学院名称", "size"),
            other_unknown_degree_count=("_degree_is_other_or_unknown", "sum"),
        )
        .reset_index()
    )
    degree_focus["ratio"] = (
        degree_focus["other_unknown_degree_count"] / degree_focus["total_count"]
    )

    for _, row in degree_focus.iterrows():
        count = int(row["other_unknown_degree_count"])
        ratio = float(row["ratio"])
        if count > 0 and ratio >= degree_concentration_threshold:
            college = str(row["学院名称"])
            rows.append(
                _abnormal_row(
                    "其他/未知学历集中",
                    "medium",
                    college,
                    "其他未知学历占比",
                    round(ratio, 4),
                    f">= {degree_concentration_threshold:.0%}",
                    f"{college} 其他或未知学历占比为 {ratio:.2%}。",
                    "建议统一学历字段口径，避免本科/硕士/博士汇总遗漏。",
                )
            )

    if not rows:
        return pd.DataFrame(columns=ABNORMAL_DATA_COLUMNS)

    severity_order = {"high": 0, "medium": 1, "low": 2}
    result = pd.DataFrame(rows, columns=ABNORMAL_DATA_COLUMNS)
    result["_severity_order"] = result["severity"].map(severity_order).fillna(9)
    return result.sort_values(
        by=["_severity_order", "anomaly_type", "dimension"], kind="stable"
    ).drop(columns=["_severity_order"]).head(max(top_n * 4, top_n)).reset_index(drop=True)


def build_chart_data(prepared_df: pd.DataFrame, top_n: int = 5) -> pd.DataFrame:
    """Build long-form chart source data suitable for writing to Excel sheets."""

    df = _ensure_prepared(prepared_df)
    rows: List[Dict[str, Any]] = []

    total_count = int(len(df))
    implemented_count = int(df["是否落实"].sum()) if total_count else 0
    unimplemented_count = total_count - implemented_count
    implementation_rate = implemented_count / total_count if total_count else 0.0

    overview = [
        ("毕业生总数", "人数", total_count, str(total_count)),
        ("去向落实人数", "人数", implemented_count, str(implemented_count)),
        ("未落实人数", "人数", unimplemented_count, str(unimplemented_count)),
        ("去向落实率", "比例", round(implementation_rate, 4), f"{implementation_rate:.2%}"),
    ]
    for order, (category, series, value, display) in enumerate(overview, start=1):
        rows.append(_chart_row("总体落实概览", category, series, value, display, order))

    if not df.empty:
        college_summary = (
            df.groupby("学院名称", dropna=False)
            .agg(total_count=("学院名称", "size"), implemented_count=("是否落实", "sum"))
            .reset_index()
        )
        college_summary["implementation_rate"] = (
            college_summary["implemented_count"] / college_summary["total_count"]
        )
        college_summary = college_summary.sort_values(
            by=["implementation_rate", "total_count"], ascending=[False, False]
        )
        for order, row in enumerate(college_summary.itertuples(index=False), start=1):
            rate = float(row.implementation_rate)
            rows.append(
                _chart_row("学院落实率", row.学院名称, "去向落实率", round(rate, 4), f"{rate:.2%}", order)
            )

        degree_summary = df.groupby("学历", dropna=False).size().reset_index(name="count")
        degree_summary = degree_summary.sort_values(by=["count", "学历"], ascending=[False, True])
        for order, row in enumerate(degree_summary.itertuples(index=False), start=1):
            rows.append(_chart_row("学历分布", row.学历, "人数", int(row.count), str(int(row.count)), order))

        unimplemented = (
            df.assign(_unimplemented=~df["是否落实"])
            .groupby("学院名称", dropna=False)["_unimplemented"]
            .sum()
            .reset_index(name="unimplemented_count")
            .sort_values(by=["unimplemented_count", "学院名称"], ascending=[False, True])
            .head(top_n)
        )
        for order, row in enumerate(unimplemented.itertuples(index=False), start=1):
            rows.append(
                _chart_row(
                    "未落实 Top N",
                    row.学院名称,
                    "未落实人数",
                    int(row.unimplemented_count),
                    str(int(row.unimplemented_count)),
                    order,
                )
            )

    return pd.DataFrame(rows, columns=CHART_DATA_COLUMNS)


def build_methodology() -> pd.DataFrame:
    """Explain quality, anomaly, and chart methodologies for downstream Excel sheets."""

    rows = [
        ("数据质量", "未知学院", "学院名称为空、未知或无法归属时记录为高风险质量问题。"),
        ("数据质量", "未知学历", "学历经标准化后不属于本科、硕士、博士、专科，或为空时记录质量问题。"),
        ("数据质量", "空毕业去向", "毕业去向为空时按未登记处理，并提示补充或确认。"),
        ("数据质量", "无法识别去向", "非空去向未命中就业、升学、出国出境、待就业等规则时按未登记处理。"),
        ("数据质量", "重复记录", "优先按学号识别重复；无学号时按学院、学历、毕业去向等关键字段识别重复。"),
        ("异常检测", "学院落实率极低", "学院样本数不少于 2 且去向落实率低于 30% 时触发。"),
        ("异常检测", "未落实人数较高", "学院未落实人数达到阈值时触发，默认阈值为 3 人。"),
        ("异常检测", "未知学院", "未知学院记录数大于 0 时触发，提示先修正归属。"),
        ("异常检测", "其他/未知学历集中", "学院内其他或未知学历占比达到 30% 时触发。"),
        ("图表数据", "总体落实概览", "提供总数、落实人数、未落实人数、落实率，便于生成概览图。"),
        ("图表数据", "学院落实率", "按学院输出落实率，便于生成排名图。"),
        ("图表数据", "学历分布", "按学历输出人数，便于生成结构图。"),
        ("图表数据", "未落实 Top N", "按学院输出未落实人数 Top N，便于生成重点跟进图。"),
    ]
    return pd.DataFrame(rows, columns=METHODOLOGY_COLUMNS)


def calculate_data_quality_score(report: pd.DataFrame, total_rows: int) -> int:
    """Calculate a 0-100 score from weighted row-level issues."""

    if total_rows <= 0:
        return 100
    if report.empty:
        return 100

    weights = {"high": 8, "medium": 4, "low": 2}
    penalty = int(report["severity"].map(weights).fillna(3).sum())
    max_penalty = max(total_rows * 10, 1)
    score = 100 - round((penalty / max_penalty) * 100)
    return int(max(0, min(100, score)))


def build_warnings(report: pd.DataFrame, abnormal_data: pd.DataFrame, score: int) -> List[Dict[str, Any]]:
    """Build concise warnings for Dify or API responses."""

    warnings: List[Dict[str, Any]] = []
    if score < 80:
        warnings.append(
            {
                "code": "DATA_QUALITY_LOW_SCORE",
                "level": "warning",
                "message": f"数据质量评分为 {score}，建议先处理高风险质量问题后再生成正式材料。",
            }
        )

    if not report.empty:
        issue_counts = report["issue_type"].value_counts().to_dict()
        for issue_type, count in issue_counts.items():
            warnings.append(
                {
                    "code": _quality_warning_code(issue_type),
                    "level": "warning",
                    "message": f"检测到 {count} 条{issue_type}。",
                    "issue_type": issue_type,
                    "count": int(count),
                }
            )

    if not abnormal_data.empty:
        anomaly_counts = abnormal_data["anomaly_type"].value_counts().to_dict()
        for anomaly_type, count in anomaly_counts.items():
            warnings.append(
                {
                    "code": _anomaly_warning_code(anomaly_type),
                    "level": "warning",
                    "message": f"发现 {count} 项异常：{anomaly_type}。",
                    "anomaly_type": anomaly_type,
                    "count": int(count),
                }
            )

    return warnings


def _has_formula_injection_risk(value: Any) -> bool:
    return isinstance(value, str) and escape_spreadsheet_formula_value(value) != value


def _quality_warning_code(issue_type: str) -> str:
    mapping = {
        "未知学院": "DATA_QUALITY_UNKNOWN_COLLEGE",
        "未知学历": "DATA_QUALITY_UNKNOWN_DEGREE",
        "空毕业去向": "DATA_QUALITY_EMPTY_DESTINATION",
        "无法识别去向": "DATA_QUALITY_UNKNOWN_DESTINATION",
        "重复记录": "DATA_QUALITY_DUPLICATE_RECORD",
        "公式注入风险": "EXCEL_FORMULA_INJECTION_ESCAPED",
    }
    return mapping.get(issue_type, "DATA_QUALITY_WARNING")


def _anomaly_warning_code(anomaly_type: str) -> str:
    mapping = {
        "学院落实率极低": "ANOMALY_COLLEGE_LOW_IMPLEMENTATION_RATE",
        "未落实人数较高": "ANOMALY_COLLEGE_HIGH_UNIMPLEMENTED_COUNT",
        "未知学院": "ANOMALY_UNKNOWN_COLLEGE",
        "其他/未知学历集中": "ANOMALY_DEGREE_CONCENTRATION",
    }
    return mapping.get(anomaly_type, "ANOMALY_WARNING")


def _prepare_with_source(df: pd.DataFrame) -> pd.DataFrame:
    source = df.copy()
    source["_source_index"] = source.index
    source["_row_number"] = source.index.astype(int) + 2

    prepared = prepare_dataframe(source)
    prepared["_raw_destination"] = prepared["毕业去向简称"]
    return prepared


def _ensure_prepared(df: pd.DataFrame) -> pd.DataFrame:
    required = {"学院名称", "学历", "毕业去向简称", "去向分类", "是否落实"}
    if required.issubset(df.columns):
        result = df.copy()
    else:
        result = _prepare_with_source(df)
    result["是否落实"] = result["是否落实"].astype(bool)
    return result


def _quality_row(
    issue_type: str,
    severity: str,
    row_number: int,
    field: str,
    value: Any,
    message: str,
    suggestion: str,
) -> Dict[str, Any]:
    return {
        "issue_type": issue_type,
        "severity": severity,
        "row_number": row_number,
        "field": field,
        "value": "" if pd.isna(value) else str(value),
        "message": message,
        "suggestion": suggestion,
    }


def _abnormal_row(
    anomaly_type: str,
    severity: str,
    dimension: str,
    metric: str,
    value: Any,
    threshold: str,
    message: str,
    suggestion: str,
) -> Dict[str, Any]:
    return {
        "anomaly_type": anomaly_type,
        "severity": severity,
        "dimension": dimension,
        "metric": metric,
        "value": value,
        "threshold": threshold,
        "message": message,
        "suggestion": suggestion,
    }


def _chart_row(
    chart_name: str,
    category: str,
    series: str,
    value: Any,
    value_display: str,
    sort_order: int,
) -> Dict[str, Any]:
    return {
        "chart_name": chart_name,
        "category": str(category),
        "series": series,
        "value": value,
        "value_display": value_display,
        "sort_order": sort_order,
    }


def _is_unknown_college(value: Any) -> bool:
    text = "" if pd.isna(value) else str(value).strip()
    return text in {"", "未知学院", "未知", "其他", "无", "nan", "None"}


def _is_unknown_degree(value: Any) -> bool:
    text = "" if pd.isna(value) else str(value).strip()
    return text == "" or text == "未知学历" or text not in KNOWN_DEGREES


def _is_unrecognized_destination(value: Any) -> bool:
    text = "" if pd.isna(value) else str(value).strip()
    if text == "":
        return False
    if text in EXPLICIT_UNREGISTERED_VALUES:
        return False
    if any(keyword in text for keyword in EXPLICIT_UNREGISTERED_KEYWORDS):
        return False
    return classify_destination(text) == "未登记"


def _duplicate_mask(df: pd.DataFrame) -> pd.Series:
    for column in RELIABLE_DUPLICATE_KEYS:
        if column in df.columns:
            values = df[column].fillna("").astype(str).str.strip()
            if values.ne("").any():
                return values.ne("") & values.duplicated(keep=False)

    return pd.Series(False, index=df.index)


def _duplicate_value(row: pd.Series) -> str:
    for column in RELIABLE_DUPLICATE_KEYS:
        if column in row and str(row.get(column, "")).strip():
            return f"{column}重复（值已隐藏）"
    return "可靠唯一标识重复（值已隐藏）"
