import json
import importlib.util
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "validate_dify_workflow_blueprint.py"


def load_validator_module():
    spec = importlib.util.spec_from_file_location("validate_dify_workflow_blueprint", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def load_blueprint() -> dict:
    path = REPO_ROOT / "docs" / "dify" / "workflow_blueprint.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_dify_blueprint_declares_expected_multi_agent_apps():
    blueprint = load_blueprint()
    apps = {app["id"]: app for app in blueprint["apps"]}
    nodes = {node["id"] for node in blueprint["nodes"]}
    api_base_url = blueprint["variables"]["environment"]["api_base_url"]

    assert set(apps) == {
        "employment_data_analysis_agent",
        "student_consultation_qa_assistant",
        "material_generation_assistant",
    }
    assert len(blueprint["nodes"]) >= 31
    assert len(blueprint["edges"]) >= 35
    assert len(blueprint["guards"]) >= 5
    assert {
        "http_excel_analyze",
        "llm_brief_writer_agent",
        "llm_brief_review_agent",
        "llm_brief_revision_agent",
        "http_consult_ask",
        "llm_consult_answer_polisher",
        "http_notice_generate",
        "llm_material_review_agent",
    }.issubset(nodes)
    assert api_base_url["default"].startswith("https://")
    assert "127.0.0.1" not in api_base_url["default"]
    assert "localhost" not in api_base_url["default"]
    assert "agent.backend_base_url" in api_base_url["deployment_note"]


def test_dify_blueprint_edges_and_app_endpoints_are_declared():
    blueprint = load_blueprint()
    nodes = {node["id"] for node in blueprint["nodes"]}

    for app in blueprint["apps"]:
        assert app["entry_node"] in nodes
        for end_node in app["end_nodes"]:
            assert end_node in nodes

    for edge in blueprint["edges"]:
        assert edge["from"] in nodes
        assert edge["to"] in nodes

    for node in blueprint["nodes"]:
        for branch in node.get("branches", []):
            assert branch["to"] in nodes
        if "on_error" in node:
            assert node["on_error"] in nodes

    for guard in blueprint["guards"]:
        for key in ("on_true", "on_false", "on_violation"):
            target = guard.get(key)
            if target:
                assert target in nodes


def test_dify_blueprint_keeps_sensitive_data_out_of_llm_nodes():
    blueprint = load_blueprint()
    guard = next(item for item in blueprint["guards"] if item["id"] == "guard_no_raw_student_data_to_llm")

    assert guard["scope"] == "all_llm_nodes"
    assert "raw_excel_rows" in guard["blocked_fields"]
    assert {"student_name", "student_id", "id_card", "phone", "email"}.issubset(
        set(guard["blocked_fields"])
    )

    llm_nodes = [node for node in blueprint["nodes"] if node["type"] == "llm"]
    assert llm_nodes
    blocked_fields = set(guard["blocked_fields"])
    for node in llm_nodes:
        assert blocked_fields.isdisjoint(set(node.get("inputs", [])))


def test_dify_workflow_blueprint_validator_accepts_current_blueprint():
    validator = load_validator_module()

    errors = validator.validate_blueprint(load_blueprint())

    assert errors == []


def test_dify_workflow_blueprint_validator_requires_publication_approval_output():
    validator = load_validator_module()
    blueprint = load_blueprint()
    notice_node = next(node for node in blueprint["nodes"] if node["id"] == "http_notice_generate")
    notice_node["output_map"].pop("publication_approval")

    errors = validator.validate_blueprint(blueprint)

    assert any("http_notice_generate.output_map" in error and "publication_approval" in error for error in errors)


def test_dify_workflow_blueprint_validator_blocks_raw_llm_inputs():
    validator = load_validator_module()
    blueprint = load_blueprint()
    llm_node = next(node for node in blueprint["nodes"] if node["id"] == "llm_brief_writer_agent")
    llm_node["inputs"].append("raw_excel_rows")

    errors = validator.validate_blueprint(blueprint)

    assert any("llm_brief_writer_agent passes blocked fields" in error for error in errors)


def test_dify_workflow_blueprint_validator_rejects_localhost_api_base_url():
    validator = load_validator_module()
    blueprint = load_blueprint()
    blueprint["variables"]["environment"]["api_base_url"]["default"] = "http://127.0.0.1:8010"

    errors = validator.validate_blueprint(blueprint)

    assert any("api_base_url.default must be an HTTPS URL" in error for error in errors)
    assert any("api_base_url.default must not point to localhost" in error for error in errors)
