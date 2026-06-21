import json

from fastapi.testclient import TestClient

from zhifutong.app import app


def test_notice_generate_redacts_public_text_and_requires_human_review():
    client = TestClient(app)
    raw_phone = "13800138000"
    raw_student_id = "202612345678"
    response = client.post(
        "/notice/generate",
        json={
            "topic": f"学生张三手机号{raw_phone}学号{raw_student_id}推荐表补办",
            "audience": "各学院",
            "deadline": "6月20日",
            "notice_type": "核查通知",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    serialized = json.dumps(payload, ensure_ascii=False)

    assert raw_phone not in serialized
    assert raw_student_id not in serialized
    assert payload["notice_redaction"]["contains_sensitive_data"] is True
    approval = payload["publication_approval"]
    assert approval["status"] == "review_required"
    assert approval["publish_allowed"] is False
    assert any(check["id"] == "sensitive_content_redacted" for check in approval["checks"])


def test_notice_review_approves_clean_notice_after_reviewer_confirmation():
    client = TestClient(app)
    notice_text = (
        "关于开展就业数据核查工作的通知\n\n"
        "各学院：\n\n"
        "请围绕就业数据核查完成材料复核，并于6月20日前反馈。\n"
    )
    response = client.post(
        "/notice/review",
        json={
            "notice_text": notice_text,
            "notice_metadata": {
                "topic": "就业数据核查",
                "audience": "各学院",
                "deadline": "6月20日",
            },
            "notice_template": {"id": "notice.check.v1", "fallback": False},
            "reviewer_confirmed": True,
        },
    )

    assert response.status_code == 200
    approval = response.json()["publication_approval"]
    assert approval["status"] == "approved"
    assert approval["publish_allowed"] is True


def test_notice_review_blocks_metadata_mismatch_even_when_confirmed():
    client = TestClient(app)
    response = client.post(
        "/notice/review",
        json={
            "notice_text": "关于开展就业数据核查工作的通知\n\n各学院：请于6月20日前反馈。",
            "notice_metadata": {
                "topic": "就业数据核查",
                "audience": "各学院",
                "deadline": "7月1日",
            },
            "notice_template": {"id": "notice.check.v1", "fallback": False},
            "reviewer_confirmed": True,
        },
    )

    assert response.status_code == 200
    approval = response.json()["publication_approval"]
    assert approval["status"] == "blocked"
    assert approval["publish_allowed"] is False
    deadline_check = next(check for check in approval["checks"] if check["id"] == "deadline_consistency")
    assert deadline_check["status"] == "fail"


def test_brief_review_approval_requires_matching_fragments_and_human_confirmation():
    client = TestClient(app)
    response = client.post(
        "/brief/review",
        json={
            "brief_text": "学校2026届纳入统计毕业生共3人，截至今日，已落实2人，待落实1人，整体毕业去向落实率66.67%。附件：各学院（部）2026届毕业生签约进展表",
            "expected_fragments": [
                {"target": "毕业生总数", "fragment": "共3人"},
                {"target": "已落实人数", "fragment": "已落实2人"},
                {"target": "未落实人数", "fragment": "待落实1人"},
                {"target": "落实率", "fragment": "66.67%"},
            ],
            "reviewer_confirmed": True,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["brief_review_summary"]["needs_revision"] is False
    assert payload["publication_approval"]["status"] == "approved"
    assert payload["publication_approval"]["publish_allowed"] is True


def test_brief_review_blocks_tampered_numbers():
    client = TestClient(app)
    response = client.post(
        "/brief/review",
        json={
            "brief_text": "学校2026届纳入统计毕业生共9人，截至今日，已落实2人，待落实1人，整体毕业去向落实率66.67%。",
            "expected_fragments": [{"target": "毕业生总数", "fragment": "共3人"}],
            "reviewer_confirmed": True,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["brief_review_summary"]["needs_revision"] is True
    assert payload["publication_approval"]["status"] == "blocked"
    assert payload["publication_approval"]["publish_allowed"] is False
