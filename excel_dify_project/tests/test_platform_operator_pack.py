import importlib.util
import json
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "prepare_platform_operator_pack.py"


def load_pack_module():
    spec = importlib.util.spec_from_file_location("prepare_platform_operator_pack", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_prepare_platform_operator_pack_generates_core_files(tmp_path):
    pack = load_pack_module()
    output_dir = tmp_path / "operator_pack"

    result = pack.prepare_operator_pack(output_dir)

    assert result["overall_status"] == "operator_action_required"
    assert (output_dir / "README.md").is_file()
    assert (output_dir / "OPERATOR_PACK_MANIFEST.json").is_file()
    assert (output_dir / "generated" / "platform_setup_bundle.md").is_file()
    assert (output_dir / "generated" / "platform_evidence_gap_report.md").is_file()
    assert (output_dir / "generated" / "deployment_config_audit.json").is_file()
    assert (output_dir / "docs" / "platform" / "app_config.json").is_file()
    assert (output_dir / "docs" / "platform" / "product_acceptance_matrix.json").is_file()
    assert (output_dir / "docs" / "PRODUCT_ACCEPTANCE_MATRIX.md").is_file()
    assert (output_dir / "docs" / "platform" / "code_blocks" / "extract_employment_summary.php").is_file()

    manifest = json.loads((output_dir / "OPERATOR_PACK_MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["schema_version"] == "zhifutong.platform_operator_pack.v1"
    assert manifest["does_not_include_real_platform_screenshots"] is True
    assert manifest["evidence_gap_status"] == "pending"
    assert manifest["training_alignment_status"] == "pass"
    assert "generated/platform_setup_bundle.md" in manifest["generated_files"].values()

    readme = (output_dir / "README.md").read_text(encoding="utf-8")
    assert "智服通平台配置操作包" in readme
    assert "不包含真实平台截图" in readme
    assert "remote_platform_smoke.py" in readme

    serialized = "\n".join(
        path.read_text(encoding="utf-8")
        for path in [
            output_dir / "README.md",
            output_dir / "OPERATOR_PACK_MANIFEST.json",
            output_dir / "generated" / "deployment_config_audit.json",
        ]
    )
    assert "api_token=" not in serialized.lower()
    assert "ZHIFUTONG_API_TOKEN=" not in serialized


def test_prepare_platform_operator_pack_refuses_existing_output_without_force(tmp_path):
    pack = load_pack_module()
    output_dir = tmp_path / "operator_pack"
    output_dir.mkdir()
    (output_dir / "existing.txt").write_text("keep", encoding="utf-8")

    try:
        pack.prepare_operator_pack(output_dir)
    except FileExistsError as exc:
        assert "--force" in str(exc)
    else:
        raise AssertionError("existing operator pack must require --force")


def test_prepare_platform_operator_pack_force_overwrites_existing_output(tmp_path):
    pack = load_pack_module()
    output_dir = tmp_path / "operator_pack"
    output_dir.mkdir()
    (output_dir / "existing.txt").write_text("remove", encoding="utf-8")

    result = pack.prepare_operator_pack(output_dir, force=True)

    assert result["overall_status"] == "operator_action_required"
    assert not (output_dir / "existing.txt").exists()
    assert (output_dir / "README.md").is_file()


def test_prepare_platform_operator_pack_cli(tmp_path):
    output_dir = tmp_path / "operator_pack"
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_PATH),
            "--output-dir",
            str(output_dir),
        ],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Platform operator pack written" in result.stdout
    assert (output_dir / "README.md").is_file()
    assert (output_dir / "OPERATOR_PACK_MANIFEST.json").is_file()
