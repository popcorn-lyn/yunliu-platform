import json
from pathlib import Path

import pandas as pd

from zhifutong.employment import build_college_degree_destination_report, build_statistics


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
