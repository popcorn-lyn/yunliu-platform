import importlib.util
import json
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "validate_training_alignment.py"
MATRIX_PATH = REPO_ROOT / "docs" / "platform" / "training_alignment.json"


def load_alignment_module():
    spec = importlib.util.spec_from_file_location("validate_training_alignment", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_training_alignment_matrix_passes_validation():
    result = subprocess.run(
        [sys.executable, str(SCRIPT_PATH)],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Training alignment validation passed" in result.stdout


def test_training_alignment_matrix_covers_required_training_points():
    matrix = json.loads(MATRIX_PATH.read_text(encoding="utf-8"))
    requirement_ids = {item["id"] for item in matrix["requirements"]}

    assert matrix["schema_version"] == "zhifutong.training_alignment.v1"
    assert "大连理工大学" in matrix["source_document"]
    assert {
        "complete_agent_application",
        "four_question_definition",
        "knowledge_base_quality",
        "plugin_api_integration",
        "code_block_processing",
        "workflow_orchestration",
        "team_only_permissions",
        "platform_evidence_package",
    } <= requirement_ids


def test_training_alignment_rejects_missing_keyword(tmp_path):
    alignment = load_alignment_module()
    matrix = json.loads(MATRIX_PATH.read_text(encoding="utf-8"))
    matrix["requirements"][0]["evidence"][0]["keywords"].append("不存在的培训对齐关键词")
    bad_matrix = tmp_path / "training_alignment.json"
    bad_matrix.write_text(json.dumps(matrix, ensure_ascii=False, indent=2), encoding="utf-8")

    errors = alignment.validate_training_alignment(bad_matrix)

    assert any("不存在的培训对齐关键词" in error for error in errors)


def test_training_alignment_rejects_missing_required_id(tmp_path):
    alignment = load_alignment_module()
    matrix = json.loads(MATRIX_PATH.read_text(encoding="utf-8"))
    matrix["requirements"] = [
        item for item in matrix["requirements"] if item["id"] != "team_only_permissions"
    ]
    bad_matrix = tmp_path / "training_alignment.json"
    bad_matrix.write_text(json.dumps(matrix, ensure_ascii=False, indent=2), encoding="utf-8")

    errors = alignment.validate_training_alignment(bad_matrix)

    assert any("team_only_permissions" in error for error in errors)
