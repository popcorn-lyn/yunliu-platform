import importlib.util
import json
import subprocess
import sys
import zipfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "build_release_package.py"
MANIFEST_PATH = REPO_ROOT / "docs" / "release_manifest.json"


def load_release_module():
    spec = importlib.util.spec_from_file_location("build_release_package", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_release_manifest_selects_safe_product_files_only():
    release = load_release_module()
    manifest = release.load_manifest(MANIFEST_PATH)
    files = release.select_release_files(release.git_tracked_files(), manifest)

    assert "docs/platform/openapi.json" in files
    assert "docs/platform/plugin_manifest.json" in files
    assert "excel_dify_project/frontend/dist/index.html" in files
    assert "excel_dify_project/sample_data/employment_sample_anonymized.xlsx" in files
    assert "excel_dify_project/scripts/preflight_release.py" in files
    assert "excel_dify_project/zhifutong/app.py" in files

    joined = "\n".join(files)
    assert "excel_dify_project/咨询/" not in joined
    assert "excel_dify_project/简报/" not in joined
    assert "excel_dify_project/0615.txt" not in files
    assert "excel_dify_project/.env" not in files
    assert "excel_dify_project/outputs/" not in joined
    assert "excel_dify_project/logs/" not in joined
    assert len(files) == len(set(files))


def test_release_manifest_records_manual_review_materials():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

    assert "excel_dify_project/咨询/" in manifest["manual_review_materials"]
    assert "excel_dify_project/简报/" in manifest["manual_review_materials"]
    assert "excel_dify_project/0615.txt" in manifest["manual_review_materials"]


def test_release_package_dry_run_lists_selected_files():
    result = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--allow-dirty", "--dry-run"],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Release package dry run" in result.stdout
    assert "docs/platform/openapi.json" in result.stdout
    assert "excel_dify_project/咨询/" not in result.stdout


def test_release_package_zip_contains_metadata(tmp_path):
    release = load_release_module()
    manifest = release.load_manifest(MANIFEST_PATH)
    files = release.select_release_files(release.git_tracked_files(), manifest)
    output_path = tmp_path / "release.zip"

    release.build_release_zip(manifest, files, output_path)

    assert output_path.is_file()
    with zipfile.ZipFile(output_path) as archive:
        names = set(archive.namelist())
        root = f"{manifest['package_name']}/"
        metadata_name = root + "RELEASE_CONTENTS.json"

        assert root + "docs/platform/openapi.json" in names
        assert root + "excel_dify_project/zhifutong/app.py" in names
        assert metadata_name in names
        assert not any("/咨询/" in name or "/简报/" in name for name in names)

        metadata = json.loads(archive.read(metadata_name).decode("utf-8"))
        assert metadata["package_name"] == manifest["package_name"]
        assert metadata["file_count"] == len(files)
        assert metadata["manual_review_materials_excluded"] == manifest["manual_review_materials"]
