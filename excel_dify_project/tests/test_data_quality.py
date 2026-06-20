import pandas as pd

from zhifutong.data_quality import (
    ABNORMAL_DATA_COLUMNS,
    CHART_DATA_COLUMNS,
    METHODOLOGY_COLUMNS,
    QUALITY_REPORT_COLUMNS,
    analyze_data_quality,
    build_chart_data,
    build_data_quality_report,
    detect_abnormal_data,
)
from zhifutong.employment import prepare_dataframe


def synthetic_employment_df():
    return pd.DataFrame(
        [
            {"学号": "SYN001", "学院": "合成学院A", "培养层次": "本科生毕业", "就业去向": "签劳动合同形式就业"},
            {"学号": "SYN002", "学院": "合成学院A", "培养层次": "本科生毕业", "就业去向": "签劳动合同形式就业"},
            {"学号": "SYN002", "学院": "合成学院A", "培养层次": "本科生毕业", "就业去向": "签劳动合同形式就业"},
            {"学号": "SYN003", "学院": "合成学院B", "培养层次": "硕士研究生", "就业去向": "待就业"},
            {"学号": "SYN004", "学院": "合成学院B", "培养层次": "博士研究生", "就业去向": "正在求职"},
            {"学号": "SYN005", "学院": "合成学院B", "培养层次": "未知学历", "就业去向": "暂未落实"},
            {"学号": "SYN006", "学院": "", "培养层次": "国际交换生", "就业去向": "无法识别的合成去向"},
            {"学号": "SYN007", "学院": None, "培养层次": "", "就业去向": ""},
            {"学号": "SYN008", "学院": "合成学院C", "培养层次": "专科", "就业去向": "境外升学"},
        ]
    )


def test_analyze_data_quality_returns_all_contract_fields():
    result = analyze_data_quality(synthetic_employment_df(), top_n=3)

    assert set(result) == {
        "data_quality_score",
        "warnings",
        "data_quality_report",
        "abnormal_data",
        "chart_data",
        "methodology",
    }
    assert isinstance(result["data_quality_score"], int)
    assert 0 <= result["data_quality_score"] <= 100
    assert isinstance(result["warnings"], list)
    assert list(result["data_quality_report"].columns) == QUALITY_REPORT_COLUMNS
    assert list(result["abnormal_data"].columns) == ABNORMAL_DATA_COLUMNS
    assert list(result["chart_data"].columns) == CHART_DATA_COLUMNS
    assert list(result["methodology"].columns) == METHODOLOGY_COLUMNS


def test_quality_report_covers_required_issue_types_with_row_context():
    report = build_data_quality_report(synthetic_employment_df())

    assert {
        "未知学院",
        "未知学历",
        "空毕业去向",
        "无法识别去向",
        "重复记录",
    }.issubset(set(report["issue_type"]))

    required_fields = {"severity", "row_number", "field", "value", "message", "suggestion"}
    assert required_fields.issubset(set(report.columns))
    assert report["row_number"].min() >= 2
    assert not report["message"].isna().any()
    assert not report["suggestion"].isna().any()


def test_duplicate_record_report_hides_student_id_value():
    report = build_data_quality_report(synthetic_employment_df())
    duplicate_values = report[report["issue_type"] == "重复记录"]["value"].tolist()

    assert duplicate_values
    assert all("SYN002" not in value for value in duplicate_values)
    assert all("值已隐藏" in value for value in duplicate_values)


def test_duplicate_detection_requires_reliable_identity_field():
    df = pd.DataFrame(
        [
            {"学院": "合成学院A", "培养层次": "本科", "就业去向": "签就业协议形式就业"},
            {"学院": "合成学院A", "培养层次": "本科", "就业去向": "签就业协议形式就业"},
        ]
    )

    report = build_data_quality_report(df)

    assert "重复记录" not in set(report["issue_type"])


def test_abnormal_detection_covers_required_anomaly_types():
    prepared = prepare_dataframe(synthetic_employment_df())

    abnormal_data = detect_abnormal_data(prepared, top_n=5)

    assert {
        "学院落实率极低",
        "未落实人数较高",
        "未知学院",
        "其他/未知学历集中",
    }.issubset(set(abnormal_data["anomaly_type"]))
    assert not abnormal_data["message"].isna().any()
    assert not abnormal_data["suggestion"].isna().any()


def test_chart_data_covers_required_chart_families():
    prepared = prepare_dataframe(synthetic_employment_df())

    chart_data = build_chart_data(prepared, top_n=3)

    assert {
        "总体落实概览",
        "学院落实率",
        "学历分布",
        "未落实 Top N",
    }.issubset(set(chart_data["chart_name"]))
    assert (chart_data["sort_order"] >= 1).all()
    assert chart_data["value"].notna().all()


def test_clean_synthetic_data_has_no_quality_issues_and_full_score():
    df = pd.DataFrame(
        [
            {"学院": "合成学院A", "培养层次": "本科", "就业去向": "签就业协议形式就业"},
            {"学院": "合成学院B", "培养层次": "硕士", "就业去向": "录取研究生"},
            {"学院": "合成学院C", "培养层次": "博士", "就业去向": "出国留学"},
        ]
    )

    result = analyze_data_quality(df)

    assert result["data_quality_score"] == 100
    assert result["data_quality_report"].empty
    assert result["warnings"] == []
