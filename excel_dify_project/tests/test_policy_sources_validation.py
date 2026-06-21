import importlib.util
import json
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "validate_policy_sources.py"
TEMPLATE_PATH = REPO_ROOT / "docs" / "policy_sources.template.json"


def load_validator():
    spec = importlib.util.spec_from_file_location("validate_policy_sources", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def write_sources(tmp_path: Path, sources: list[dict]) -> Path:
    path = tmp_path / "policy_sources.json"
    path.write_text(json.dumps({"sources": sources}, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def safe_source(**overrides):
    source = {
        "名称": "大连理工大学就业信息网政策文件",
        "列表页URL": "https://job.dlut.edu.cn/policy/",
        "文件类型": ["html", "pdf"],
        "启用": True,
        "更新频率": "weekly",
        "访问要求": "public",
        "个人信息规则": "只抓公开政策文件，不抓取含真实学生个人信息的材料。",
        "备注": "公开栏目，每周检查。",
    }
    source.update(overrides)
    return source


def test_policy_source_template_passes_with_placeholders_allowed():
    validator = load_validator()

    findings = validator.validate_policy_sources(TEMPLATE_PATH, allow_placeholders=True)

    assert findings == []


def test_policy_source_validation_cli_passes_default_template():
    result = subprocess.run(
        [sys.executable, str(SCRIPT_PATH)],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Policy source validation passed" in result.stdout


def test_policy_source_validation_rejects_http_and_placeholder_real_source(tmp_path):
    validator = load_validator()
    sources_path = write_sources(
        tmp_path,
        [
            safe_source(列表页URL="http://job.dlut.edu.cn/policy/"),
            safe_source(名称="占位来源", 列表页URL="https://example.edu.cn/policy/"),
        ],
    )

    findings = validator.validate_policy_sources(sources_path)
    rendered = "\n".join(finding.format() for finding in findings)

    assert "absolute HTTPS URL" in rendered
    assert "placeholder example host" in rendered


def test_policy_source_validation_requires_governance_fields(tmp_path):
    validator = load_validator()
    sources_path = write_sources(
        tmp_path,
        [
            safe_source(
                文件类型=["xlsx"],
                启用="yes",
                更新频率="hourly",
                访问要求="login",
                个人信息规则="定期抓取资料。",
            )
        ],
    )

    findings = validator.validate_policy_sources(sources_path)
    rendered = "\n".join(finding.format() for finding in findings)

    assert "unsupported file types: xlsx" in rendered
    assert "enabled/启用 must be true or false" in rendered
    assert "update_frequency/更新频率" in rendered
    assert "access_requirement/访问要求" in rendered
    assert "pii_policy/个人信息规则" in rendered
