from zhifutong.notice import build_notice_package, build_notice_text
from zhifutong.app import app
from fastapi.testclient import TestClient


def test_build_notice_text_keeps_default_compatibility():
    text = build_notice_text("报送就业相关材料", "各学部、学院", "6月20日")

    assert isinstance(text, str)
    assert text.startswith("关于报送就业相关材料的通知")
    assert "各学部、学院：" in text
    assert "请于6月20日完成报送" in text
    assert "学生服务中心（学生就业指导中心）" in text


def test_build_notice_package_supports_five_notice_types():
    cases = [
        ("催报通知", "notice.urge.v1", "一、报送内容"),
        ("会议通知", "notice.meeting.v1", "一、会议主题"),
        ("核查通知", "notice.check.v1", "一、核查范围"),
        ("情况通报", "notice.bulletin.v1", "一、总体情况"),
        ("工作总结", "notice.summary.v1", "一、工作概况"),
    ]

    texts = []
    for notice_type, template_id, unique_heading in cases:
        package = build_notice_package("毕业去向数据", "各学院", "6月20日", notice_type)
        texts.append(package["text"])

        assert package["notice_type"] == notice_type
        assert package["requested_type"] == notice_type
        assert package["template"]["id"] == template_id
        assert package["template"]["name"] == notice_type
        assert package["template"]["fallback"] is False
        assert package["metadata"]["topic"] == "毕业去向数据"
        assert package["metadata"]["audience"] == "各学院"
        assert package["metadata"]["deadline"] == "6月20日"
        assert unique_heading in package["text"]

    assert len(set(texts)) == len(cases)


def test_build_notice_text_accepts_notice_type_argument():
    text = build_notice_text("就业推进", "各学院", "周五下午", notice_type="会议通知")

    assert text.startswith("关于召开就业推进会议的通知")
    assert "参会人员" in text
    assert "周五下午召开专题会议" in text


def test_unknown_notice_type_falls_back_to_default_template():
    package = build_notice_package("就业材料", "各学院", "明天", "不存在的模板")

    assert package["notice_type"] == "催报通知"
    assert package["requested_type"] == "不存在的模板"
    assert package["template"]["fallback"] is True
    assert package["template"]["id"] == "notice.urge.v1"
    assert package["text"].startswith("关于就业材料的通知")


def test_notice_type_aliases_resolve_to_supported_template():
    package = build_notice_package("就业材料", "各学院", "明天", "总结")

    assert package["notice_type"] == "工作总结"
    assert package["template"]["fallback"] is True
    assert package["text"].startswith("就业材料工作总结")


def test_notice_generate_api_returns_template_metadata():
    client = TestClient(app)

    response = client.post(
        "/notice/generate",
        json={
            "topic": "就业数据核查",
            "audience": "各学院",
            "deadline": "6月20日",
            "notice_type": "核查通知",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "success"
    assert payload["notice_type"] == "核查通知"
    assert payload["notice_template"]["id"] == "notice.check.v1"
    assert payload["notice_metadata"]["topic"] == "就业数据核查"
    assert "一、核查范围" in payload["notice_text"]
    assert "llm_prompt" in payload
