import json
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from zhifutong.app import app
from zhifutong.config import settings
from zhifutong.employment import (
    build_college_degree_destination_report,
    build_final_summary_report,
    build_statistics,
)


SAMPLE_DIR = Path(__file__).resolve().parent.parent / "sample_data"


def test_sample_excel_matches_expected_statistics():
    df = pd.read_excel(SAMPLE_DIR / "employment_sample_anonymized.xlsx", engine="openpyxl")
    expected = json.loads((SAMPLE_DIR / "expected_statistics.json").read_text(encoding="utf-8"))

    stat = build_statistics(df)

    scalar_keys = [
        "original_rows",
        "included_rows",
        "college_count",
        "degree_count",
        "total_count",
        "employed_count",
        "further_study_count",
        "abroad_count",
        "waiting_count",
        "unregistered_count",
        "implemented_count",
        "unimplemented_count",
        "implementation_rate",
    ]
    actual_scalars = {key: stat[key] for key in scalar_keys}
    assert actual_scalars == expected["summary"]

    actual_degree_summary = stat["degree_summary"].to_dict(orient="records")
    assert actual_degree_summary == expected["degree_summary"]

    actual_college_summary = stat["college_summary"].to_dict(orient="records")
    assert actual_college_summary == expected["college_summary"]


def test_sample_college_degree_destination_report_shape_and_counts():
    df = pd.read_excel(SAMPLE_DIR / "employment_sample_anonymized.xlsx", engine="openpyxl")

    report = build_college_degree_destination_report(df)

    assert list(report.columns) == [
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
        "落实率",
    ]
    assert int(report["小计"].sum()) == 8
    assert int(report["落实人数"].sum()) == 5
    assert int(report["未落实人数"].sum()) == 3


def test_final_summary_report_includes_other_degree_in_total():
    df = pd.read_excel(SAMPLE_DIR / "employment_sample_anonymized.xlsx", engine="openpyxl")

    report = build_final_summary_report(df)
    total_row = report[report["学院名称"] == "合计"].iloc[0]

    assert "其他学历人数" in report.columns
    assert int(total_row["其他学历人数"]) == 1
    assert int(total_row["其他学历落实人数"]) == 1
    assert int(total_row["总计人数"]) == 8
    assert int(total_row["总计落实人数"]) == 5


def test_excel_analyze_returns_stage1_quality_fields_and_workbook_sheets():
    client = TestClient(app)
    sample_path = SAMPLE_DIR / "employment_sample_anonymized.xlsx"

    with sample_path.open("rb") as file_obj:
        response = client.post(
            "/excel/analyze",
            files={
                "excel_file": (
                    "employment_sample_anonymized.xlsx",
                    file_obj,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "success"
    assert isinstance(payload["data_quality_score"], int)
    assert "warnings" in payload
    assert "abnormal_data" in payload
    assert "quality_report_summary" in payload
    assert "chart_data" in payload
    assert payload["methodology_sheet"] == "统计口径说明"
    assert "brief_review_summary" in payload
    assert payload["brief_review_summary"]["checked"] == len(payload["brief_quality_checks"])
    assert payload["brief_review_summary"]["needs_revision"] is False

    expected_fragments = payload["brief_expected_fragments"]
    assert isinstance(expected_fragments, list)
    assert expected_fragments
    assert all({"target", "fragment"}.issubset(item) for item in expected_fragments)

    output_path = settings.output_dir / payload["output_filename"]
    brief_path = settings.output_dir / payload["brief_filename"]
    try:
        workbook = load_workbook(output_path, read_only=True)
        assert {
            "统计口径说明",
            "数据质量报告",
            "异常检测",
            "图表数据",
            "脱敏明细_含分类",
        }.issubset(set(workbook.sheetnames))
    finally:
        if output_path.exists():
            output_path.unlink()
        if brief_path.exists():
            brief_path.unlink()
