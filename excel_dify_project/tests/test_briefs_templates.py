import pandas as pd
from fastapi.testclient import TestClient

from zhifutong.app import app
from zhifutong.briefs import (
    BRIEF_ATTACHMENT_TITLE,
    BRIEF_REVIEW_AGENT_NAME,
    build_brief_expected_fragments,
    build_brief_review_summary,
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

    numeric_checks = [
        item for item in package["quality_checks"]
        if item["check"] == "数字一致性"
    ]
    assert all(item["severity"] == "info" for item in numeric_checks)
    assert all(item["traced_value"] for item in numeric_checks)
    assert all(item["agent"] == "审核校验智能体" for item in package["quality_checks"])

    review_summary = package["review_summary"]
    assert review_summary["checked"] == len(package["quality_checks"])
    assert review_summary["passed"] == len(package["quality_checks"])
    assert review_summary["failed"] == 0
    assert review_summary["needs_revision"] is False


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


def test_quality_check_marks_tampered_key_number_high_severity_and_summary_needs_revision():
    stat, final_summary_report = build_synthetic_brief_inputs()
    package = build_employment_brief_package(
        stat,
        final_summary_report,
        issue_no="2609",
        report_date="2026年06月15日",
    )
    broken_text = package["brief_text"].replace("共7人", "共9人")

    checks = check_brief_quality(broken_text, stat, final_summary_report)

    total_check = next(
        item for item in checks
        if item["check"] == "数字一致性" and item["target"] == "毕业生总数"
    )
    assert total_check["status"] == "fail"
    assert total_check["severity"] == "high"
    assert total_check["traced_value"] == "毕业生总数=7（期望片段：共7人）"

    review_summary = build_brief_review_summary(checks)
    assert review_summary["needs_revision"] is True
    assert review_summary["failed"] == 1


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


def build_brief_review_inputs():
    stat, final_summary_report = build_synthetic_brief_inputs()
    package = build_employment_brief_package(
        stat,
        final_summary_report,
        issue_no="2609",
        report_date="2026年06月15日",
    )
    fragments = build_brief_expected_fragments(stat, final_summary_report)
    return package["brief_text"], fragments


def test_brief_review_api_passes_when_fragments_match_brief():
    client = TestClient(app)
    brief_text, fragments = build_brief_review_inputs()

    response = client.post(
        "/brief/review",
        json={"brief_text": brief_text, "expected_fragments": fragments},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "success"
    assert payload["review_agent"] == BRIEF_REVIEW_AGENT_NAME
    assert failed_checks(payload["brief_quality_checks"]) == []
    assert payload["brief_review_summary"]["needs_revision"] is False
    assert payload["brief_review_summary"]["checked"] == len(payload["brief_quality_checks"])


def test_brief_review_api_flags_tampered_number_as_high_severity_fail():
    client = TestClient(app)
    brief_text, fragments = build_brief_review_inputs()

    tampered_fragments = []
    for item in fragments:
        if item["target"] == "毕业生总数":
            item = {**item, "fragment": "共999人"}
        tampered_fragments.append(item)

    response = client.post(
        "/brief/review",
        json={"brief_text": brief_text, "expected_fragments": tampered_fragments},
    )

    assert response.status_code == 200
    payload = response.json()
    total_check = next(
        item for item in payload["brief_quality_checks"]
        if item["check"] == "数字一致性" and item["target"] == "毕业生总数"
    )
    assert total_check["status"] == "fail"
    assert total_check["severity"] == "high"
    assert payload["brief_review_summary"]["needs_revision"] is True


def test_brief_review_api_rejects_invalid_payload():
    client = TestClient(app)

    empty_text = client.post(
        "/brief/review",
        json={"brief_text": "   ", "expected_fragments": []},
    )
    assert empty_text.status_code == 400
    assert empty_text.json()["status"] == "error"
    assert "error_detail" not in empty_text.json()

    bad_fragments = client.post(
        "/brief/review",
        json={"brief_text": "一些简报正文", "expected_fragments": "not-a-list"},
    )
    assert bad_fragments.status_code == 400
    assert bad_fragments.json()["status"] == "error"
