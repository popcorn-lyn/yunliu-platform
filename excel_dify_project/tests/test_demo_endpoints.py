from fastapi.testclient import TestClient

from zhifutong.app import app


def test_root_redirects_to_spa():
    client = TestClient(app)

    response = client.get("/", follow_redirects=False)

    assert response.status_code in (302, 307)
    assert response.headers["location"] == "/app/"


def test_legacy_serves_static_workbench():
    client = TestClient(app)

    response = client.get("/legacy")

    assert response.status_code == 200
    assert "智服通工作台" in response.text
    assert 'href="/static/styles.css"' in response.text
    assert 'src="/static/app.js"' in response.text


def test_spa_app_served_from_build():
    client = TestClient(app)

    response = client.get("/app/")

    assert response.status_code == 200
    assert '<div id="app">' in response.text
    assert "/app/assets/" in response.text


def test_static_assets_are_served():
    client = TestClient(app)

    css = client.get("/static/styles.css")
    js = client.get("/static/app.js")

    assert css.status_code == 200
    assert "demo-panel" in css.text
    assert js.status_code == 200
    assert "loadSampleData" in js.text


def test_demo_status_exposes_sample_and_steps():
    client = TestClient(app)

    response = client.get("/demo/status")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ready"
    assert payload["sample_data_url"] == "/sample-data/employment.xlsx"
    assert [step["id"] for step in payload["steps"]] == [
        "analysis",
        "brief",
        "notice",
        "qa",
        "files",
    ]
    assert any("脱敏" in item for item in payload["privacy"])


def test_sample_employment_data_downloads_anonymized_workbook():
    client = TestClient(app)

    response = client.get("/sample-data/employment.xlsx")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert "employment_sample_anonymized.xlsx" in response.headers["content-disposition"]
    assert response.content.startswith(b"PK")
