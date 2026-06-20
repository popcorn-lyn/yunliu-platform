from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from zhifutong.frontend_dist import validate_frontend_dist


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DIST = PROJECT_ROOT / "frontend" / "dist"
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "validate_frontend_dist.py"


def write_dist(tmp_path: Path, index_html: str, assets: dict[str, str] | None = None) -> Path:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text(index_html, encoding="utf-8")
    for relative_path, content in (assets or {}).items():
        path = dist / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return dist


def valid_index() -> str:
    return """<!doctype html>
<html>
  <head>
    <script type="module" src="/app/assets/app.js"></script>
    <link rel="stylesheet" href="/app/assets/app.css">
  </head>
  <body><div id="app"></div></body>
</html>
"""


def test_current_frontend_dist_validation_passes():
    assert validate_frontend_dist(DIST) == []


def test_frontend_dist_validation_cli_passes_for_committed_build():
    result = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--dist", str(DIST)],
        cwd=PROJECT_ROOT,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Frontend dist validation passed" in result.stdout


def test_frontend_dist_validation_rejects_missing_referenced_asset(tmp_path):
    dist = write_dist(tmp_path, valid_index(), {"assets/app.css": "body { color: #111; }"})

    findings = validate_frontend_dist(dist)

    assert any("assets/app.js" in finding.source and "does not exist" in finding.message for finding in findings)


def test_frontend_dist_validation_rejects_external_asset_reference(tmp_path):
    dist = write_dist(
        tmp_path,
        valid_index().replace("/app/assets/app.js", "https://cdn.example.edu/app.js"),
        {"assets/app.css": "body { color: #111; }"},
    )

    findings = validate_frontend_dist(dist)

    assert any("external asset references" in finding.message for finding in findings)


def test_frontend_dist_validation_rejects_assets_outside_app_mount(tmp_path):
    dist = write_dist(
        tmp_path,
        valid_index().replace("/app/assets/app.css", "/assets/app.css"),
        {"assets/app.js": "console.log('ok')", "assets/app.css": "body { color: #111; }"},
    )

    findings = validate_frontend_dist(dist)

    assert any("must be mounted under /app/" in finding.message for finding in findings)


def test_frontend_dist_validation_rejects_vite_dev_client_marker(tmp_path):
    dist = write_dist(
        tmp_path,
        valid_index().replace("/app/assets/app.js", "/app/@vite/client"),
        {"assets/app.css": "body { color: #111; }"},
    )

    findings = validate_frontend_dist(dist)

    assert any("development marker" in finding.message for finding in findings)
