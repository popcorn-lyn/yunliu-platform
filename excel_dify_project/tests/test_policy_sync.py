import importlib.util
import json
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "sync_policies.py"


def load_sync_module():
    spec = importlib.util.spec_from_file_location("sync_policies", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def safe_source(**overrides):
    source = {
        "名称": "大连理工大学就业信息网政策文件",
        "列表页URL": "https://job.dlut.edu.cn/policy/",
        "文件类型": ["html", "pdf", "docx"],
        "启用": True,
        "更新频率": "weekly",
        "访问要求": "public",
        "个人信息规则": "只抓公开政策文件，不抓取含真实学生个人信息的材料。",
        "备注": "公开栏目，每周检查。",
    }
    source.update(overrides)
    return source


def write_sources(tmp_path: Path, sources: list[dict]) -> Path:
    path = tmp_path / "policy_sources.json"
    path.write_text(json.dumps({"sources": sources}, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def test_policy_sync_plan_records_staging_and_safeguards(tmp_path):
    sync = load_sync_module()
    sources_path = write_sources(tmp_path, [safe_source()])

    plan = sync.build_sync_plan(sources_path, tmp_path / "policies")

    assert plan["overall_status"] == "ready"
    assert plan["sources_file"] == str(sources_path)
    assert plan["sources"][0]["status"] == "ready"
    assert plan["sources"][0]["target_dir"].endswith(plan["sources"][0]["id"])
    assert "downloads are staged outside Git" in "\n".join(plan["sources"][0]["safeguards"])
    assert "fetch list page" in plan["sources"][0]["next_action"]


def test_policy_sync_extracts_only_allowed_policy_links():
    sync = load_sync_module()
    html = """
    <a href="/policy/guide.pdf">就业手续指南</a>
    <a href="notice.html" title="就业通知">通知正文</a>
    <a href="/private/detail.xlsx">学生明细</a>
    <a href="mailto:teacher@example.edu">邮箱</a>
    """

    candidates = sync.extract_candidate_links(html, "https://job.dlut.edu.cn/policy/", ["html", "pdf"])

    assert [item["file_type"] for item in candidates] == ["pdf", "html"]
    assert candidates[0]["url"] == "https://job.dlut.edu.cn/policy/guide.pdf"
    assert candidates[1]["title"] == "就业通知"
    assert all("xlsx" not in item["url"] for item in candidates)


def test_policy_sync_cli_writes_json_and_markdown_reports(tmp_path):
    sources_path = write_sources(tmp_path, [safe_source()])
    output = tmp_path / "policy_sync.json"
    markdown = tmp_path / "policy_sync.md"

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_PATH),
            "--sources",
            str(sources_path),
            "--target-dir",
            str(tmp_path / "policies"),
            "--output",
            str(output),
            "--markdown-output",
            str(markdown),
        ],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Policy sync: ready" in result.stdout
    assert json.loads(output.read_text(encoding="utf-8"))["overall_status"] == "ready"
    assert "智服通政策来源同步报告" in markdown.read_text(encoding="utf-8")
