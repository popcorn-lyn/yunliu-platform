import pandas as pd
import pytest

from zhifutong.employment import classify_destination, normalize_degree, prepare_dataframe


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("签就业协议形式就业", "就业"),
        ("科研助理", "就业"),
        ("录取研究生", "升学"),
        ("境外升学", "出国出境"),
        ("出国留学", "出国出境"),
        ("正在求职", "待就业"),
        ("暂未落实", "待就业"),
        ("暂无就业意愿", "待就业"),
        ("无就业意愿", "待就业"),
        ("未登记", "未登记"),
        ("无", "未登记"),
        ("空", "未登记"),
        ("空白三方已就业", "就业"),
        ("无单位就业", "就业"),
        ("", "未登记"),
        (None, "未登记"),
        ("无法识别的合成去向", "未登记"),
    ],
)
def test_classify_destination(raw, expected):
    assert classify_destination(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("本科生毕业", "本科"),
        (" 本 科 ", "本科"),
        ("硕士研究生", "硕士"),
        ("硕士生毕业", "硕士"),
        ("博士研究生", "博士"),
        ("博士生毕业", "博士"),
        ("高职专科", "专科"),
        ("", "未知学历"),
        (None, "未知学历"),
        ("国际交换生", "国际交换生"),
    ],
)
def test_normalize_degree(raw, expected):
    assert normalize_degree(raw) == expected


def test_prepare_dataframe_accepts_header_aliases_and_adds_flags():
    df = pd.DataFrame(
        [
            {"学院": "合成学院A", "培养层次": "本科生毕业", "就业去向": "签劳动合同形式就业"},
            {"学院": "合成学院B", "培养层次": "硕士研究生", "就业去向": "待就业"},
        ]
    )

    prepared = prepare_dataframe(df)

    assert prepared["学历"].tolist() == ["本科", "硕士"]
    assert prepared["去向分类"].tolist() == ["就业", "待就业"]
    assert prepared["是否落实"].tolist() == [True, False]
