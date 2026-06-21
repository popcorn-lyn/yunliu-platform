import json
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
DOCS_ROOT = REPO_ROOT / "docs"
MANIFEST_PATH = DOCS_ROOT / "platform" / "plugin_manifest.json"
OPENAPI_PATH = DOCS_ROOT / "platform" / "openapi.json"


def load_manifest() -> dict:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def test_platform_plugin_manifest_declares_required_plugins_and_auth():
    manifest = load_manifest()

    assert manifest["base_url_variable"] == "ZHIFUTONG_API_BASE_URL"
    assert manifest["auth"]["type"] == "bearer"
    assert manifest["auth"]["header"] == "Authorization"
    assert manifest["auth"]["required_for_public_deploy"] is True
    assert "${ZHIFUTONG_API_TOKEN}" in manifest["auth"]["value_template"]

    plugins = {plugin["id"]: plugin for plugin in manifest["plugins"]}
    assert set(plugins) == {"employment_analyze", "notice_generate", "consult_ask"}
    assert plugins["employment_analyze"]["path"] == "/excel/analyze"
    assert plugins["employment_analyze"]["content_type"] == "multipart/form-data"
    assert plugins["notice_generate"]["path"] == "/notice/generate"
    assert plugins["notice_generate"]["content_type"] == "application/json"
    assert plugins["consult_ask"]["path"] == "/consult/ask"
    assert plugins["consult_ask"]["content_type"] == "application/json"


def test_platform_plugin_manifest_keeps_outputs_unique_and_reviewable():
    manifest = load_manifest()

    for plugin in manifest["plugins"]:
        output_variables = [output["variable"] for output in plugin["outputs"]]
        assert len(output_variables) == len(set(output_variables))
        assert plugin["success_condition"]
        assert plugin["branch_hints"]
        assert plugin["privacy"]

        for input_item in plugin["inputs"]:
            assert input_item["name"]
            assert input_item["location"] in {"form", "query", "json"}
            assert isinstance(input_item["required"], bool)

        for output_item in plugin["outputs"]:
            assert output_item["field"]
            assert output_item["variable"]
            assert output_item["type"] in {
                "array",
                "boolean",
                "number",
                "object",
                "string",
            }
            assert isinstance(output_item["required"], bool)


def test_platform_plugin_manifest_is_linked_from_delivery_docs():
    manifest = load_manifest()
    spec_doc = (DOCS_ROOT / "PLATFORM_PLUGIN_SPEC.md").read_text(encoding="utf-8")
    config_doc = (DOCS_ROOT / "PLATFORM_CONFIGURATION_CHECKLIST.md").read_text(
        encoding="utf-8"
    )
    checklist_doc = (DOCS_ROOT / "FINAL_DELIVERY_CHECKLIST.md").read_text(
        encoding="utf-8"
    )
    package_doc = (DOCS_ROOT / "COMPETITION_PACKAGE.md").read_text(encoding="utf-8")

    for plugin in manifest["plugins"]:
        assert plugin["display_name"] in spec_doc
        assert plugin["path"] in spec_doc
        assert plugin["display_name"] in config_doc
        assert plugin["path"] in config_doc

    for doc in [config_doc, checklist_doc, package_doc]:
        assert "docs/PLATFORM_PLUGIN_SPEC.md" in doc
        assert "docs/platform/plugin_manifest.json" in doc
        assert "docs/platform/openapi.json" in doc

    assert "agent.backend_base_url" in config_doc
    assert "https://your-demo-domain.example" in config_doc
    assert "http://127.0.0.1:8010" not in config_doc


def test_platform_plugin_openapi_file_is_valid_json_and_present():
    openapi = json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))

    assert openapi["openapi"].startswith("3.")
    assert set(openapi["paths"]) == {
        plugin["path"]
        for plugin in load_manifest()["plugins"]
    }
