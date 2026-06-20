import importlib.util
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "export_platform_setup_bundle.py"


def load_bundle_module():
    spec = importlib.util.spec_from_file_location("export_platform_setup_bundle", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_export_platform_setup_bundle_contains_copy_ready_material(tmp_path):
    bundle = load_bundle_module()
    output_path = tmp_path / "platform_setup_bundle.md"

    bundle.export_platform_setup_bundle(output_path=output_path)

    content = output_path.read_text(encoding="utf-8")
    assert "# 智服通平台配置单页复制包" in content
    assert "智服通学生服务中心智能体" in content
    assert "你是大连理工大学学生服务中心的办公智能体" in content
    assert "上传一份就业 Excel，帮我生成就业统计摘要。" in content
    assert "就业数据分析插件" in content
    assert "`POST /excel/analyze`" in content
    assert "docs/platform/code_blocks/extract_employment_summary.php" in content
    assert "```php\n<?php" in content
    assert "final_product_gate.py" in content
    assert "平台 Secret 保存 `ZHIFUTONG_API_TOKEN`" in content
    assert "ZHIFUTONG_API_TOKEN=" not in content
    assert "api_token=" not in content.lower()


def test_export_platform_setup_bundle_cli_writes_requested_file(tmp_path):
    output_path = tmp_path / "bundle.md"
    result = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--output", str(output_path)],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Platform setup bundle written to" in result.stdout
    assert output_path.is_file()
    assert "OpenAPI 导入核对" in output_path.read_text(encoding="utf-8")


def test_export_platform_setup_bundle_rejects_missing_code_block(tmp_path):
    bundle = load_bundle_module()
    config_path = tmp_path / "app_config.json"
    original = (REPO_ROOT / "docs" / "platform" / "app_config.json").read_text(encoding="utf-8")
    config_path.write_text(
        original.replace(
            "docs/platform/code_blocks/extract_employment_summary.php",
            "docs/platform/code_blocks/missing.php",
        ),
        encoding="utf-8",
    )

    try:
        bundle.export_platform_setup_bundle(
            output_path=tmp_path / "bundle.md",
            config_path=config_path,
        )
    except RuntimeError as exc:
        assert "code block file missing" in str(exc)
    else:
        raise AssertionError("missing code block should fail bundle export")
