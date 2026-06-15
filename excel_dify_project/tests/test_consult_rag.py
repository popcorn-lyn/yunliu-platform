from zhifutong import consult


def test_consult_hit_returns_citable_source_details(monkeypatch):
    knowledge = [
        {
            "source": "三方协议办理.docx",
            "section": "三方协议盖章流程",
            "content": "学生完成网签后，下载三方协议。学院审核无误后盖章，再到学生服务大厅办理学校盖章。",
        },
        {
            "source": "档案转递.docx",
            "section": "档案去向确认",
            "content": "档案转递应确认接收单位名称、地址和联系人。",
        },
    ]
    monkeypatch.setattr(consult, "load_consult_knowledge", lambda: knowledge)

    result = consult.answer_consult_question("三方协议怎么盖章？")

    assert result["status"] == "success"
    assert result["sources"] == ["三方协议办理.docx"]
    assert result["sources_detail"][0]["source"] == "三方协议办理.docx"
    assert result["sources_detail"][0]["section"] == "三方协议盖章流程"
    assert "学生服务大厅办理学校盖章" in result["sources_detail"][0]["snippet"]
    assert result["sources_detail"][0]["score"] >= consult.MIN_RELEVANCE_SCORE
    assert "三方协议办理.docx / 三方协议盖章流程" in result["answer"]


def test_consult_not_found_transfers_to_human_without_fabrication(monkeypatch):
    monkeypatch.setattr(
        consult,
        "load_consult_knowledge",
        lambda: [
            {
                "source": "就业手续.docx",
                "section": "网签办理",
                "content": "网签完成后，学生应在就业网确认单位信息。",
            }
        ],
    )

    result = consult.answer_consult_question("校园卡丢了在哪里补办？")

    assert result["status"] == "not_found"
    assert result["sources"] == []
    assert result["sources_detail"] == []
    assert "转人工" in result["answer"]
    assert "人工核实" in result["llm_prompt"]
    assert "网签完成后" not in result["llm_prompt"]


def test_consult_llm_prompt_only_contains_retrieved_references(monkeypatch):
    knowledge = [
        {
            "source": "空白三方.docx",
            "section": "空白三方领取",
            "content": "空白三方需先在就业网提交申请，学院审核通过后到学生服务大厅领取。",
        },
        {
            "source": "档案转递.docx",
            "section": "档案转递",
            "content": "档案转递材料包含接收函和调档信息。",
        },
    ]
    monkeypatch.setattr(consult, "load_consult_knowledge", lambda: knowledge)

    result = consult.answer_consult_question("空白三方怎么领取？")

    assert result["status"] == "success"
    assert "空白三方需先在就业网提交申请" in result["llm_prompt"]
    assert "资料来源：空白三方.docx" in result["llm_prompt"]
    assert "档案转递材料" not in result["llm_prompt"]
    assert "资料来源：档案转递.docx" not in result["llm_prompt"]


def test_consult_section_split_prefers_headings_questions_and_steps():
    text = """
# 三方协议办理
1. 学生在就业网发起网签申请。
2. 学院审核通过后下载协议。
3. 到学生服务大厅办理学校盖章。

问：推荐表在哪里打印？
答：推荐表可在就业网申请，自助打印后按学院要求盖章。
"""

    sections = consult.split_consult_sections(text, "咨询资料.md")

    assert sections == [
        {
            "source": "咨询资料.md",
            "section": "三方协议办理",
            "content": "1. 学生在就业网发起网签申请。\n2. 学院审核通过后下载协议。\n3. 到学生服务大厅办理学校盖章。",
        },
        {
            "source": "咨询资料.md",
            "section": "问：推荐表在哪里打印？",
            "content": "问：推荐表在哪里打印？\n答：推荐表可在就业网申请，自助打印后按学院要求盖章。",
        },
    ]
