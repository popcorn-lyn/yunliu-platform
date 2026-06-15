import pandas as pd

from zhifutong.briefs import (
    BRIEF_ATTACHMENT_TITLE,
    build_brief_expected_fragments,
    build_employment_brief_package,
    check_brief_quality,
)
from zhifutong.employment import build_final_summary_report, build_statistics


def synthetic_brief_df():
    return pd.DataFrame(
        [
            {"学院": "合成学院A", "培养层次": "本科生毕业", "就业去向": "签就业协议形式就业"},
            {"学院": "合成学院A", "培养层次": "本科生毕业", "就业去向": "录取研究生"},
            {"学院": "合成学院B", "培养层次": "硕士研究生", "就业去向": "出国留学"},
            {"学院": "合成学院B", "培养层次": "硕士研究生", "就业去向": "待就业"},
            {"学院": "合成学院C", "培养层次": "博士研究生", "就业去向": "签劳动合同形式就业"},
            {"学院": "合成学院C", "培养层次": "博士研究生", "就业去向": "未登记"},
            {"学院": "合成学院D", "培养层次": "专科", "就业去向": "其他录用形式就业"},
        ]
    )


def build_synthetic_brief_inputs():
    df = synthetic_brief_df()
    return build_statistics(df), build_final_summary_report(df)


def failed_checks(checks):
    return [item for item in checks if item["status"] == "fail"]


def test_brief_package_uses_structured_template_sections_and_sources():
    stat, final_summary_report = build_synthetic_brief_inputs()

    package = build_employment_brief_package(
        stat,
        final_summary_report,
        issue_no="2609",
        report_date="2026年06月15日",
    )

    sections = package["sections"]
    assert package["template_name"] == "就业进展情况通报模板"
    assert [section["section"] for section in sections] == [
        "header",
        "editor_note",
        "progress",
        "suggestions",
        "distribution",
    ]
    assert sections[2]["title"] == "一、2026届毕业生就业工作进展情况"
    assert sections[3]["title"] == "二、风险提示与工作建议"
    assert package["data_sources"] == [
        "overall_summary",
        "final_summary_report",
        "college_summary",
        "unimplemented_summary",
    ]


def test_brief_numbers_are_traceable_to_stat_and_final_summary_report():
    stat, final_summary_report = build_synthetic_brief_inputs()

    package = build_employment_brief_package(
        stat,
        final_summary_report,
        issue_no="2609",
        report_date="2026年06月15日",
    )
    brief_text = package["brief_text"]

    for item in build_brief_expected_fragments(stat, final_summary_report):
        assert item["fragment"] in brief_text

    assert "其他学历1人，已落实1人，毕业去向落实率100.00%" in brief_text
    assert failed_checks(package["quality_checks"]) == []


def test_quality_check_finds_missing_key_numbers_from_final_summary_report():
    stat, final_summary_report = build_synthetic_brief_inputs()
    package = build_employment_brief_package(
        stat,
        final_summary_report,
        issue_no="2609",
        report_date="2026年06月15日",
    )
    broken_text = package["brief_text"].replace("本科2人", "本科若干人")

    checks = check_brief_quality(broken_text, stat, final_summary_report)

    missing = [
        item for item in checks
        if item["check"] == "数字一致性" and item["status"] == "fail"
    ]
    assert any(item["target"] == "本科人数" for item in missing)


def test_quality_check_finds_unsupported_year_over_year_claims():
    stat, final_summary_report = build_synthetic_brief_inputs()
    package = build_employment_brief_package(
        stat,
        final_summary_report,
        issue_no="2609",
        report_date="2026年06月15日",
    )
    unsupported_text = package["brief_text"] + "\n整体落实率同比提升3个百分点。"

    checks = check_brief_quality(unsupported_text, stat, final_summary_report)

    yoy_check = next(item for item in checks if item["check"] == "虚构同比检查")
    assert yoy_check["status"] == "fail"
    assert "同比" in yoy_check["message"]


def test_quality_check_finds_missing_attachment():
    stat, final_summary_report = build_synthetic_brief_inputs()
    package = build_employment_brief_package(
        stat,
        final_summary_report,
        issue_no="2609",
        report_date="2026年06月15日",
    )
    no_attachment_text = package["brief_text"].replace(f"附件：{BRIEF_ATTACHMENT_TITLE}", "")

    checks = check_brief_quality(no_attachment_text, stat, final_summary_report)

    attachment_check = next(item for item in checks if item["check"] == "附件完整性")
    assert attachment_check["status"] == "fail"
    assert BRIEF_ATTACHMENT_TITLE in attachment_check["message"]
