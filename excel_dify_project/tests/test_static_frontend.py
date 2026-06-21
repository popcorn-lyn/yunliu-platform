from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "static"
FRONTEND_SRC = ROOT / "frontend" / "src"


def read_static(name: str) -> str:
    return (STATIC / name).read_text(encoding="utf-8")


def read_frontend_source(name: str) -> str:
    return (FRONTEND_SRC / name).read_text(encoding="utf-8")


def test_static_frontend_files_exist():
    assert (STATIC / "index.html").is_file()
    assert (STATIC / "styles.css").is_file()
    assert (STATIC / "app.js").is_file()


def test_index_declares_core_workbench_entries():
    html = read_static("index.html")

    assert 'href="/static/styles.css"' in html
    assert 'src="/static/app.js"' in html
    assert 'data-core-section="data-analysis"' in html
    assert 'data-core-section="notice-generation"' in html
    assert 'data-core-section="consult-qa"' in html
    assert 'data-core-section="file-list"' in html
    assert "演示模式" in html
    assert "一键载入脱敏样例数据" in html


def test_app_js_contains_sample_upload_status_error_and_citation_logic():
    js = read_static("app.js")

    assert "loadSampleData" in js
    assert "/sample-data/employment.xlsx" in js
    assert "DataTransfer" in js
    assert "uploadStatus" in js
    assert "try {" in js and "catch (error)" in js
    assert "renderConsultSources" in js
    assert "citations" in js


def test_vue_api_supports_token_protected_deployments():
    api_js = read_frontend_source("api.js")

    assert "getApiToken" in api_js
    assert "Authorization" in api_js
    assert "withApiToken" in api_js
    assert "downloadFile" in api_js
    assert "api_token" in api_js


def test_vue_downloads_use_authorized_blob_requests_not_token_links():
    analysis = read_frontend_source("views/AnalysisView.vue")
    files = read_frontend_source("views/FilesView.vue")

    for source in (analysis, files):
        assert "downloadFile" in source
        assert "withApiToken" not in source
        assert 'tag="a"' not in source
        assert ":href=" not in source


def test_vue_demo_mode_scrolls_to_step_results():
    helper = read_frontend_source("demoScroll.js")
    analysis = read_frontend_source("views/AnalysisView.vue")
    notice = read_frontend_source("views/NoticeView.vue")
    consult = read_frontend_source("views/ConsultView.vue")
    files = read_frontend_source("views/FilesView.vue")
    styles = read_frontend_source("styles.css")

    assert "scrollToDemoAnchor" in helper
    assert "scrollIntoView" in helper
    assert 'data-demo-anchor="analysis-results"' in analysis
    assert 'data-demo-anchor="brief-review"' in analysis
    assert 'data-demo-anchor="notice-result"' in notice
    assert 'data-demo-anchor="consult-result"' in consult
    assert 'data-demo-anchor="files-result"' in files
    assert "[data-demo-anchor]" in styles


def test_css_has_responsive_and_overflow_guards():
    css = read_static("styles.css")

    assert "@media (max-width: 980px)" in css
    assert "@media (max-width: 620px)" in css
    assert "overflow-wrap: anywhere" in css
    assert "min-width: 0" in css
