import json
from pathlib import Path


def load_blueprint() -> dict:
    repo_root = Path(__file__).resolve().parents[2]
    path = repo_root / "docs" / "dify" / "workflow_blueprint.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_dify_blueprint_declares_expected_multi_agent_apps():
    blueprint = load_blueprint()
    apps = {app["id"]: app for app in blueprint["apps"]}
    nodes = {node["id"] for node in blueprint["nodes"]}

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
