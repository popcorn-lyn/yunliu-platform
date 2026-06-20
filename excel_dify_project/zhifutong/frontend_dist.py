"""Validation helpers for the built Vue workbench."""

from __future__ import annotations

from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlparse


DEFAULT_MOUNT_PATH = "/app"
TEXT_FILE_SUFFIXES = {
    ".css",
    ".html",
    ".js",
    ".json",
    ".map",
    ".svg",
    ".txt",
    ".webmanifest",
}
INDEX_DEV_MARKERS = (
    "localhost",
    "127.0.0.1",
    "@vite/client",
    "/@vite/",
    "/src/",
    "node_modules",
)
DIST_DEV_MARKERS = (
    "@vite/client",
    "/@vite/",
)


@dataclass(frozen=True)
class FrontendDistFinding:
    source: str
    message: str

    def format(self) -> str:
        return f"{self.source}: {self.message}"


@dataclass(frozen=True)
class AssetReference:
    tag: str
    attribute: str
    value: str


class IndexAssetParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.references: list[AssetReference] = []
        self.has_app_root = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._collect(tag, attrs)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._collect(tag, attrs)

    def _collect(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {key.lower(): value for key, value in attrs if value is not None}
        if tag.lower() == "div" and attr_map.get("id") == "app":
            self.has_app_root = True

        for attribute in ("href", "src"):
            value = attr_map.get(attribute)
            if value:
                self.references.append(
                    AssetReference(tag=tag.lower(), attribute=attribute, value=value.strip())
                )


def _display_path(path: Path, dist_dir: Path) -> str:
    try:
        return str(path.relative_to(dist_dir))
    except ValueError:
        return str(path)


def _is_ignored_reference(value: str) -> bool:
    lowered = value.lower()
    return not value or lowered.startswith(("data:", "mailto:", "tel:", "#"))


def _local_asset_path(
    reference: AssetReference,
    dist_dir: Path,
    mount_path: str,
    findings: list[FrontendDistFinding],
) -> Path | None:
    value = reference.value
    if _is_ignored_reference(value):
        return None

    parsed = urlparse(value)
    source = f"index.html {reference.tag}[{reference.attribute}]={value}"
    if parsed.scheme or parsed.netloc:
        findings.append(
            FrontendDistFinding(source, "external asset references are not allowed in the release build")
        )
        return None

    path = unquote(parsed.path)
    normalized_mount = mount_path.rstrip("/")
    if path.startswith(normalized_mount + "/"):
        relative_path = path[len(normalized_mount) + 1 :]
    elif path.startswith("/"):
        findings.append(
            FrontendDistFinding(source, f"absolute asset references must be mounted under {normalized_mount}/")
        )
        return None
    else:
        relative_path = path

    if not relative_path or relative_path.endswith("/"):
        return None

    candidate = (dist_dir / relative_path).resolve()
    resolved_dist = dist_dir.resolve()
    if not candidate.is_relative_to(resolved_dist):
        findings.append(FrontendDistFinding(source, "asset reference escapes frontend dist"))
        return None
    return candidate


def _read_text(path: Path, findings: list[FrontendDistFinding], dist_dir: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        findings.append(FrontendDistFinding(_display_path(path, dist_dir), f"file is not valid UTF-8: {exc}"))
    except OSError as exc:
        findings.append(FrontendDistFinding(_display_path(path, dist_dir), f"file cannot be read: {exc}"))
    return ""


def validate_frontend_dist(dist_dir: Path, mount_path: str = DEFAULT_MOUNT_PATH) -> list[FrontendDistFinding]:
    """Return release-blocking findings for the built frontend dist directory."""

    findings: list[FrontendDistFinding] = []
    if not dist_dir.is_dir():
        return [FrontendDistFinding(str(dist_dir), "frontend dist directory does not exist")]

    index_path = dist_dir / "index.html"
    if not index_path.is_file():
        return [FrontendDistFinding("index.html", "frontend dist index.html does not exist")]

    index_html = _read_text(index_path, findings, dist_dir)
    if not index_html:
        findings.append(FrontendDistFinding("index.html", "frontend dist index.html is empty"))
        return findings

    for marker in INDEX_DEV_MARKERS:
        if marker in index_html:
            findings.append(
                FrontendDistFinding("index.html", f"release index contains development marker: {marker}")
            )

    parser = IndexAssetParser()
    parser.feed(index_html)
    if not parser.has_app_root:
        findings.append(FrontendDistFinding("index.html", "Vue app root <div id=\"app\"> is missing"))

    local_assets: list[Path] = []
    for reference in parser.references:
        asset_path = _local_asset_path(reference, dist_dir, mount_path, findings)
        if asset_path is not None:
            local_assets.append(asset_path)

    if not any(path.suffix == ".js" for path in local_assets):
        findings.append(FrontendDistFinding("index.html", "JavaScript asset reference is missing"))
    if not any(path.suffix == ".css" for path in local_assets):
        findings.append(FrontendDistFinding("index.html", "CSS asset reference is missing"))

    for asset_path in sorted(set(local_assets)):
        source = _display_path(asset_path, dist_dir)
        if not asset_path.is_file():
            findings.append(FrontendDistFinding(source, "referenced asset does not exist"))
            continue
        if asset_path.stat().st_size == 0:
            findings.append(FrontendDistFinding(source, "referenced asset is empty"))

    for path in sorted(dist_dir.rglob("*")):
        if not path.is_file() or path.suffix not in TEXT_FILE_SUFFIXES:
            continue
        text = _read_text(path, findings, dist_dir)
        for marker in DIST_DEV_MARKERS:
            if marker in text:
                findings.append(
                    FrontendDistFinding(
                        _display_path(path, dist_dir),
                        f"release asset contains Vite dev marker: {marker}",
                    )
                )

    return findings
