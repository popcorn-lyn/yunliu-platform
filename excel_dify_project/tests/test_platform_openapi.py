import json
import re
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
DOCS_ROOT = REPO_ROOT / "docs"
MANIFEST_PATH = DOCS_ROOT / "platform" / "plugin_manifest.json"
OPENAPI_PATH = DOCS_ROOT / "platform" / "openapi.json"
ERROR_CODES_PATH = DOCS_ROOT / "ERROR_CODES.md"
ERROR_CODE_TABLE_PATTERN = re.compile(r"^\| `([A-Z0-9_]+)` \|", re.MULTILINE)

OPENAPI_TYPE_BY_MANIFEST_TYPE = {
    "array": "array",
    "boolean": "boolean",
    "number": "number",
    "object": "object",
    "string": "string",
}


def load_manifest() -> dict:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def load_openapi() -> dict:
    return json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))


def load_error_codes() -> set[str]:
    return set(ERROR_CODE_TABLE_PATTERN.findall(ERROR_CODES_PATH.read_text(encoding="utf-8")))


def schema_from_ref(openapi: dict, ref: str) -> dict:
    prefix = "#/components/schemas/"
    assert ref.startswith(prefix)
    return openapi["components"]["schemas"][ref.removeprefix(prefix)]


def test_platform_openapi_declares_security_and_importable_paths():
    manifest = load_manifest()
    openapi = load_openapi()

    assert openapi["openapi"].startswith("3.")
    assert openapi["info"]["title"] == "智服通平台插件 API"
    assert openapi["components"]["securitySchemes"]["ZhifutongBearer"]["type"] == "http"
    assert openapi["components"]["securitySchemes"]["ZhifutongBearer"]["scheme"] == "bearer"
    server = openapi["servers"][0]
    assert server["url"] == "{baseUrl}"
    assert "agent.backend_base_url" in server["description"]
    default_base_url = server["variables"]["baseUrl"]["default"]
    assert default_base_url.startswith("https://")
    assert "127.0.0.1" not in default_base_url
    assert "localhost" not in default_base_url

    paths = openapi["paths"]
    for plugin in manifest["plugins"]:
        path_item = paths[plugin["path"]]
        operation = path_item[plugin["method"].lower()]
        assert operation["operationId"] == plugin["id"]
        assert operation["summary"] == plugin["display_name"]
        assert {"ZhifutongBearer": []} in openapi["security"]
        assert "200" in operation["responses"]


def test_platform_openapi_request_inputs_match_manifest():
    manifest = load_manifest()
    openapi = load_openapi()

    for plugin in manifest["plugins"]:
        operation = openapi["paths"][plugin["path"]][plugin["method"].lower()]
        parameters = {
            parameter["name"]: parameter
            for parameter in operation.get("parameters", [])
        }

        request_body = operation.get("requestBody", {})
        request_content = request_body.get("content", {})

        if plugin["content_type"] == "multipart/form-data":
            schema = request_content["multipart/form-data"]["schema"]
            assert schema["properties"]["excel_file"]["format"] == "binary"
            assert "excel_file" in schema.get("required", [])
        else:
            json_schema = request_content["application/json"]["schema"]
            schema = schema_from_ref(openapi, json_schema["$ref"])
            properties = schema["properties"]
            required = set(schema.get("required", []))
            for input_item in plugin["inputs"]:
                if input_item["location"] != "json":
                    continue
                assert input_item["name"] in properties
                if input_item["required"]:
                    assert input_item["name"] in required

        for input_item in plugin["inputs"]:
            if input_item["location"] != "query":
                continue
            assert input_item["name"] in parameters
            assert parameters[input_item["name"]]["in"] == "query"
            assert parameters[input_item["name"]]["required"] is input_item["required"]


def test_platform_openapi_response_outputs_match_manifest():
    manifest = load_manifest()
    openapi = load_openapi()

    for plugin in manifest["plugins"]:
        operation = openapi["paths"][plugin["path"]][plugin["method"].lower()]
        response_schema = operation["responses"]["200"]["content"]["application/json"]["schema"]
        schema = schema_from_ref(openapi, response_schema["$ref"])
        properties = schema["properties"]
        required = set(schema.get("required", []))

        for output in plugin["outputs"]:
            field = output["field"]
            assert field in properties, f"{plugin['id']} missing OpenAPI response field {field}"
            assert properties[field]["type"] == OPENAPI_TYPE_BY_MANIFEST_TYPE[output["type"]]
            if output["required"]:
                assert field in required


def test_platform_openapi_public_error_schema_exposes_stable_error_codes():
    manifest = load_manifest()
    openapi = load_openapi()
    error_codes = load_error_codes()
    public_error_response = openapi["components"]["responses"]["PublicError"]
    public_error_schema = openapi["components"]["schemas"]["PublicError"]
    properties = public_error_schema["properties"]
    required = set(public_error_schema["required"])

    assert public_error_response["content"]["application/json"]["schema"]["$ref"] == "#/components/schemas/PublicError"
    assert {"status", "message"} <= required
    assert "error_code" not in required
    assert properties["status"]["const"] == "error"
    assert properties["message"]["type"] == "string"
    assert properties["error_code"]["type"] == "string"
    assert set(properties["error_code"]["enum"]) == error_codes
    assert {
        "UPLOAD_FILE_MISSING",
        "UPLOAD_FILE_TOO_LARGE",
        "EXCEL_REQUIRED_COLUMNS_MISSING",
        "DATA_QUALITY_LOW_SCORE",
        "CONSULT_EMPTY_QUESTION",
        "REQUEST_MISSING_FIELD",
        "OUTPUT_FILE_NOT_FOUND",
        "RBAC_SCOPE_DENIED",
    } <= set(properties["error_code"]["enum"])

    for plugin in manifest["plugins"]:
        operation = openapi["paths"][plugin["path"]][plugin["method"].lower()]
        for status_code in ("400", "401", "403"):
            assert operation["responses"][status_code]["$ref"] == "#/components/responses/PublicError"

    analyze = openapi["paths"]["/excel/analyze"]["post"]
    assert analyze["responses"]["413"]["$ref"] == "#/components/responses/PublicError"


def test_platform_openapi_is_linked_from_delivery_docs():
    openapi = load_openapi()
    assert "/excel/analyze" in openapi["paths"]

    for name in [
        "PLATFORM_PLUGIN_SPEC.md",
        "PLATFORM_CONFIGURATION_CHECKLIST.md",
        "COMPETITION_PACKAGE.md",
        "FINAL_DELIVERY_CHECKLIST.md",
        "HANDOVER.md",
    ]:
        content = (DOCS_ROOT / name).read_text(encoding="utf-8")
        assert "docs/platform/openapi.json" in content
