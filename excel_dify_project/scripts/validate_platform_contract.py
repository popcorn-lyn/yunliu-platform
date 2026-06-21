#!/usr/bin/env python3
"""Validate platform plugin contracts against docs and the live FastAPI app."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
DEFAULT_MANIFEST = REPO_ROOT / "docs" / "platform" / "plugin_manifest.json"
DEFAULT_OPENAPI = REPO_ROOT / "docs" / "platform" / "openapi.json"
DEFAULT_ERROR_CODES_DOC = REPO_ROOT / "docs" / "ERROR_CODES.md"
SAMPLE_EXCEL = PROJECT_ROOT / "sample_data" / "employment_sample_anonymized.xlsx"
REQUIRED_PLUGIN_IDS = {"employment_analyze", "notice_generate", "consult_ask"}
PUBLIC_ERROR_RESPONSE_REF = "#/components/responses/PublicError"
PUBLIC_ERROR_SCHEMA_REF = "#/components/schemas/PublicError"
COMMON_PUBLIC_ERROR_STATUSES = {"400", "401", "403"}
ERROR_CODE_TABLE_PATTERN = re.compile(r"^\| `([A-Z0-9_]+)` \|", re.MULTILINE)
LOCALHOST_NAMES = {"127.0.0.1", "localhost", "::1"}
OPENAPI_TYPE_BY_MANIFEST_TYPE = {
    "array": "array",
    "boolean": "boolean",
    "number": "number",
    "object": "object",
    "string": "string",
}
PYTHON_TYPE_BY_MANIFEST_TYPE = {
    "array": list,
    "boolean": bool,
    "number": (int, float),
    "object": dict,
    "string": str,
}


if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def reexec_with_project_venv() -> None:
    venv_python = PROJECT_ROOT / ".venv" / "bin" / "python"
    if not venv_python.is_file():
        return
    if Path(sys.prefix).resolve() == (PROJECT_ROOT / ".venv").resolve():
        return
    os.execv(str(venv_python), [str(venv_python), *sys.argv])


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def load_error_codes(path: Path) -> set[str]:
    return set(ERROR_CODE_TABLE_PATTERN.findall(path.read_text(encoding="utf-8")))


def schema_from_ref(openapi: dict[str, Any], ref: str) -> dict[str, Any]:
    prefix = "#/components/schemas/"
    if not ref.startswith(prefix):
        raise RuntimeError(f"unsupported schema ref: {ref}")
    return openapi["components"]["schemas"][ref.removeprefix(prefix)]


def plugins_by_id(manifest: dict[str, Any]) -> dict[str, dict[str, Any]]:
    plugins = manifest.get("plugins", [])
    if not isinstance(plugins, list):
        return {}
    return {str(plugin.get("id", "")): plugin for plugin in plugins if isinstance(plugin, dict)}


def validate_manifest_shape(manifest: dict[str, Any], errors: list[str]) -> None:
    plugins = plugins_by_id(manifest)
    missing = REQUIRED_PLUGIN_IDS - set(plugins)
    if missing:
        errors.append("plugin_manifest missing required plugin ids: " + ", ".join(sorted(missing)))
    if manifest.get("auth", {}).get("required_for_public_deploy") is not True:
        errors.append("plugin_manifest.auth.required_for_public_deploy must be true")
    for plugin_id, plugin in sorted(plugins.items()):
        if plugin.get("method") != "POST":
            errors.append(f"{plugin_id}.method must be POST")
        if not str(plugin.get("path", "")).startswith("/"):
            errors.append(f"{plugin_id}.path must be absolute")
        if not plugin.get("inputs"):
            errors.append(f"{plugin_id}.inputs must not be empty")
        if not plugin.get("outputs"):
            errors.append(f"{plugin_id}.outputs must not be empty")


def validate_openapi_contract(
    manifest: dict[str, Any],
    openapi: dict[str, Any],
    expected_error_codes: set[str],
    errors: list[str],
) -> None:
    if not str(openapi.get("openapi", "")).startswith("3."):
        errors.append("openapi version must start with 3.")
    security = openapi.get("components", {}).get("securitySchemes", {}).get("ZhifutongBearer", {})
    if security.get("type") != "http" or security.get("scheme") != "bearer":
        errors.append("openapi must declare ZhifutongBearer bearer auth")
    validate_openapi_server(openapi, errors)
    validate_public_error_contract(openapi, expected_error_codes, errors)

    paths = openapi.get("paths", {})
    for plugin in plugins_by_id(manifest).values():
        plugin_id = plugin["id"]
        path = plugin.get("path")
        method = str(plugin.get("method", "")).lower()
        operation = paths.get(path, {}).get(method)
        if not operation:
            errors.append(f"openapi missing operation for {plugin_id}: {method.upper()} {path}")
            continue
        if operation.get("operationId") != plugin_id:
            errors.append(f"openapi operationId for {plugin_id} must match plugin id")
        if "200" not in operation.get("responses", {}):
            errors.append(f"openapi operation for {plugin_id} must declare 200 response")
        validate_operation_public_errors(plugin, operation, errors)
        validate_openapi_inputs(plugin, operation, openapi, errors)
        validate_openapi_outputs(plugin, operation, openapi, errors)


def validate_openapi_server(openapi: dict[str, Any], errors: list[str]) -> None:
    servers = openapi.get("servers")
    if not isinstance(servers, list) or not servers:
        errors.append("openapi must declare a server using the baseUrl variable")
        return
    server = servers[0]
    if not isinstance(server, dict):
        errors.append("openapi servers[0] must be an object")
        return
    if server.get("url") != "{baseUrl}":
        errors.append("openapi server url must use the {baseUrl} variable")
    description = str(server.get("description", ""))
    if "agent.backend_base_url" not in description:
        errors.append("openapi server description must mention agent.backend_base_url")

    base_url = server.get("variables", {}).get("baseUrl", {})
    if not isinstance(base_url, dict):
        errors.append("openapi server baseUrl variable must be an object")
        return
    default = str(base_url.get("default", "")).strip()
    if not default:
        errors.append("openapi server baseUrl.default is required")
        return
    parsed = urlparse(default)
    if parsed.scheme != "https" or not parsed.netloc:
        errors.append("openapi server baseUrl.default must be an HTTPS URL")
    if parsed.hostname in LOCALHOST_NAMES:
        errors.append("openapi server baseUrl.default must not point to localhost")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        errors.append("openapi server baseUrl.default must not contain credentials, query strings, or fragments")


def validate_public_error_contract(
    openapi: dict[str, Any],
    expected_error_codes: set[str],
    errors: list[str],
) -> None:
    public_error_response = openapi.get("components", {}).get("responses", {}).get("PublicError", {})
    public_error_schema = openapi.get("components", {}).get("schemas", {}).get("PublicError", {})
    response_schema_ref = (
        public_error_response.get("content", {})
        .get("application/json", {})
        .get("schema", {})
        .get("$ref")
    )
    if response_schema_ref != PUBLIC_ERROR_SCHEMA_REF:
        errors.append("openapi PublicError response must reference components.schemas.PublicError")

    properties = public_error_schema.get("properties", {})
    required = set(public_error_schema.get("required", []))
    for field in ("status", "message", "error_code"):
        if field not in properties:
            errors.append(f"openapi PublicError schema missing field {field}")
    for field in ("status", "message"):
        if field not in required:
            errors.append(f"openapi PublicError schema must require {field}")
    if "error_code" in required:
        errors.append("openapi PublicError.error_code must stay optional for compatible public errors")
    if properties.get("status", {}).get("const") != "error":
        errors.append("openapi PublicError.status must be const error")
    if properties.get("message", {}).get("type") != "string":
        errors.append("openapi PublicError.message must be string")
    if properties.get("error_code", {}).get("type") != "string":
        errors.append("openapi PublicError.error_code must be string")
    enum_values = properties.get("error_code", {}).get("enum")
    if not isinstance(enum_values, list) or not enum_values:
        errors.append("openapi PublicError.error_code must declare enum values from docs/ERROR_CODES.md")
        return

    enum_codes = {str(item) for item in enum_values}
    missing = expected_error_codes - enum_codes
    extra = enum_codes - expected_error_codes
    if missing:
        errors.append(
            "openapi PublicError.error_code enum missing docs/ERROR_CODES.md codes: "
            + ", ".join(sorted(missing))
        )
    if extra:
        errors.append(
            "openapi PublicError.error_code enum has codes not documented in docs/ERROR_CODES.md: "
            + ", ".join(sorted(extra))
        )


def validate_operation_public_errors(
    plugin: dict[str, Any],
    operation: dict[str, Any],
    errors: list[str],
) -> None:
    plugin_id = plugin["id"]
    responses = operation.get("responses", {})
    for status in sorted(COMMON_PUBLIC_ERROR_STATUSES):
        if responses.get(status, {}).get("$ref") != PUBLIC_ERROR_RESPONSE_REF:
            errors.append(f"openapi operation for {plugin_id} must declare {status} PublicError response")
    if plugin_id == "employment_analyze" and responses.get("413", {}).get("$ref") != PUBLIC_ERROR_RESPONSE_REF:
        errors.append("openapi operation for employment_analyze must declare 413 PublicError response")


def validate_openapi_inputs(
    plugin: dict[str, Any],
    operation: dict[str, Any],
    openapi: dict[str, Any],
    errors: list[str],
) -> None:
    plugin_id = plugin["id"]
    parameters = {parameter["name"]: parameter for parameter in operation.get("parameters", [])}
    request_body = operation.get("requestBody", {})
    request_content = request_body.get("content", {})

    if plugin.get("content_type") == "multipart/form-data":
        schema = request_content.get("multipart/form-data", {}).get("schema", {})
        properties = schema.get("properties", {})
        required = set(schema.get("required", []))
    else:
        json_schema = request_content.get("application/json", {}).get("schema", {})
        schema = schema_from_ref(openapi, json_schema.get("$ref", ""))
        properties = schema.get("properties", {})
        required = set(schema.get("required", []))

    for input_item in plugin.get("inputs", []):
        name = input_item["name"]
        location = input_item["location"]
        if location == "query":
            parameter = parameters.get(name)
            if not parameter:
                errors.append(f"openapi {plugin_id} missing query parameter {name}")
                continue
            if parameter.get("required") is not input_item.get("required"):
                errors.append(f"openapi {plugin_id}.{name} query required flag differs from manifest")
            continue

        if name not in properties:
            errors.append(f"openapi {plugin_id} missing request field {name}")
        if input_item.get("required") and name not in required:
            errors.append(f"openapi {plugin_id}.{name} must be required")
        if input_item.get("type") == "file" and properties.get(name, {}).get("format") != "binary":
            errors.append(f"openapi {plugin_id}.{name} must be binary file")


def validate_openapi_outputs(
    plugin: dict[str, Any],
    operation: dict[str, Any],
    openapi: dict[str, Any],
    errors: list[str],
) -> None:
    plugin_id = plugin["id"]
    response_schema = (
        operation.get("responses", {})
        .get("200", {})
        .get("content", {})
        .get("application/json", {})
        .get("schema", {})
    )
    schema = schema_from_ref(openapi, response_schema.get("$ref", ""))
    properties = schema.get("properties", {})
    required = set(schema.get("required", []))

    for output in plugin.get("outputs", []):
        field = output["field"]
        if field not in properties:
            errors.append(f"openapi {plugin_id} missing response field {field}")
            continue
        expected_type = OPENAPI_TYPE_BY_MANIFEST_TYPE[output["type"]]
        if properties[field].get("type") != expected_type:
            errors.append(f"openapi {plugin_id}.{field} type differs from manifest")
        if output.get("required") and field not in required:
            errors.append(f"openapi {plugin_id}.{field} must be required")


def validate_live_routes(manifest: dict[str, Any], errors: list[str]) -> None:
    from zhifutong.app import app

    live_paths = app.openapi().get("paths", {})
    for plugin in plugins_by_id(manifest).values():
        path = plugin.get("path")
        method = str(plugin.get("method", "")).lower()
        if method not in live_paths.get(path, {}):
            errors.append(f"FastAPI app missing live route for {plugin['id']}: {method.upper()} {path}")


def assert_manifest_outputs_match_payload(plugin: dict[str, Any], payload: dict[str, Any], errors: list[str]) -> None:
    plugin_id = plugin["id"]
    for output in plugin.get("outputs", []):
        field = output["field"]
        if field not in payload:
            errors.append(f"live response {plugin_id} missing manifest output field: {field}")
            continue
        if not output.get("required"):
            continue
        expected_type = output["type"]
        if not isinstance(payload[field], PYTHON_TYPE_BY_MANIFEST_TYPE[expected_type]):
            errors.append(f"live response {plugin_id}.{field} type differs from manifest")
            continue
        if expected_type == "number" and isinstance(payload[field], bool):
            errors.append(f"live response {plugin_id}.{field} must be a number, not boolean")
        if expected_type == "string" and not payload[field].strip():
            errors.append(f"live response {plugin_id}.{field} must be a non-empty string")


def validate_live_smoke(manifest: dict[str, Any], errors: list[str]) -> None:
    from fastapi.testclient import TestClient

    from zhifutong import consult
    from zhifutong.app import app

    plugins = plugins_by_id(manifest)
    client = TestClient(app)

    employment = plugins.get("employment_analyze")
    if employment:
        with SAMPLE_EXCEL.open("rb") as file_obj:
            response = client.post(
                employment["path"],
                files={
                    "excel_file": (
                        SAMPLE_EXCEL.name,
                        file_obj,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
                },
            )
        validate_live_response(employment, response, errors)

    notice = plugins.get("notice_generate")
    if notice:
        response = client.post(
            notice["path"],
            json={
                "topic": "就业数据核查",
                "audience": "各学部、学院",
                "deadline": "2026年6月20日17:00前",
                "notice_type": "核查通知",
            },
        )
        validate_live_response(notice, response, errors)

    consult_plugin = plugins.get("consult_ask")
    if consult_plugin:
        original_loader = consult.load_consult_knowledge
        original_provider = consult.get_default_embedding_provider
        consult.load_consult_knowledge = lambda: [
            {
                "source": "网签三方说明.md",
                "section": "网上签约后纸质三方",
                "content": "网签完成后，如学校或单位要求纸质三方，学生可在就业网下载协议并按学院、学校盖章流程办理。",
            }
        ]
        consult.get_default_embedding_provider = lambda: None
        try:
            response = client.post(consult_plugin["path"], json={"question": "网签后还需要纸质三方吗？"})
        finally:
            consult.load_consult_knowledge = original_loader
            consult.get_default_embedding_provider = original_provider
        validate_live_response(consult_plugin, response, errors)


def validate_live_response(plugin: dict[str, Any], response: Any, errors: list[str]) -> None:
    if response.status_code != 200:
        errors.append(f"live response {plugin['id']} returned HTTP {response.status_code}")
        return
    try:
        payload = response.json()
    except Exception as exc:
        errors.append(f"live response {plugin['id']} is not JSON: {exc}")
        return
    assert_manifest_outputs_match_payload(plugin, payload, errors)


def validate_platform_contract(
    manifest_path: Path = DEFAULT_MANIFEST,
    openapi_path: Path = DEFAULT_OPENAPI,
    error_codes_doc_path: Path = DEFAULT_ERROR_CODES_DOC,
    *,
    run_live_smoke: bool = True,
) -> list[str]:
    errors: list[str] = []
    manifest = load_json(manifest_path)
    openapi = load_json(openapi_path)
    expected_error_codes = load_error_codes(error_codes_doc_path)
    if not expected_error_codes:
        errors.append("docs/ERROR_CODES.md must define at least one table error code")
    validate_manifest_shape(manifest, errors)
    validate_openapi_contract(manifest, openapi, expected_error_codes, errors)
    validate_live_routes(manifest, errors)
    if run_live_smoke:
        validate_live_smoke(manifest, errors)
    return errors


def main() -> int:
    reexec_with_project_venv()

    parser = argparse.ArgumentParser(description="Validate Zhifutong platform plugin contracts.")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--openapi", type=Path, default=DEFAULT_OPENAPI)
    parser.add_argument("--error-codes-doc", type=Path, default=DEFAULT_ERROR_CODES_DOC)
    parser.add_argument(
        "--skip-live-smoke",
        action="store_true",
        help="Only validate manifest/OpenAPI/live route shape, without sample API calls.",
    )
    args = parser.parse_args()

    try:
        errors = validate_platform_contract(
            args.manifest,
            args.openapi,
            args.error_codes_doc,
            run_live_smoke=not args.skip_live_smoke,
        )
    except Exception as exc:
        print(f"platform contract validation failed: {exc}", file=sys.stderr)
        return 1

    if errors:
        print("Platform contract validation failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    print("Platform contract validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
