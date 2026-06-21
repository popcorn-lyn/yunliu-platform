"""Persist safe generated-file authorization metadata."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any


REGISTRY_FILENAME = ".generated_files_registry.json"


def registry_path(output_dir: Path) -> Path:
    return output_dir / REGISTRY_FILENAME


def normalize_metadata(filename: str, metadata: dict[str, Any]) -> dict[str, Any]:
    college_scope = metadata.get("college_scope", ())
    if isinstance(college_scope, str):
        college_scope_values = tuple(item.strip() for item in college_scope.split(",") if item.strip())
    else:
        college_scope_values = tuple(str(item).strip() for item in college_scope or () if str(item).strip())

    return {
        "file_kind": str(metadata.get("file_kind", "")).strip(),
        "created_by_role": str(metadata.get("created_by_role", "")).strip(),
        "resource_scope": str(metadata.get("resource_scope", "")).strip(),
        "college_scope": college_scope_values,
        "created_at": str(metadata.get("created_at") or datetime.now().isoformat(timespec="seconds")),
    }


def load_generated_file_registry(output_dir: Path) -> dict[str, dict[str, Any]]:
    path = registry_path(output_dir)
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(payload, dict):
        return {}

    files = payload.get("files", {})
    if not isinstance(files, dict):
        return {}

    result: dict[str, dict[str, Any]] = {}
    for filename, metadata in files.items():
        safe_name = Path(str(filename)).name
        if not safe_name or safe_name != filename or not isinstance(metadata, dict):
            continue
        result[safe_name] = normalize_metadata(safe_name, metadata)
    return result


def prune_missing_generated_files(
    output_dir: Path,
    files: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    return {
        filename: normalize_metadata(filename, metadata)
        for filename, metadata in files.items()
        if Path(filename).name == filename and (output_dir / filename).is_file()
    }


def save_generated_file_registry(output_dir: Path, files: dict[str, dict[str, Any]]) -> None:
    path = registry_path(output_dir)
    safe_files = {
        Path(filename).name: normalize_metadata(Path(filename).name, metadata)
        for filename, metadata in files.items()
        if Path(filename).name == filename
    }
    payload = {
        "schema_version": "zhifutong.generated_file_registry.v1",
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "files": safe_files,
    }

    try:
        output_dir.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_suffix(path.suffix + ".tmp")
        tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        tmp_path.replace(path)
    except OSError:
        return
