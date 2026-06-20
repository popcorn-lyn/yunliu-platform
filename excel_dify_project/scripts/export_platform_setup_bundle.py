#!/usr/bin/env python3
"""Export a single copy-paste platform setup bundle."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
DEFAULT_CONFIG = REPO_ROOT / "docs" / "platform" / "app_config.json"
DEFAULT_PLUGIN_MANIFEST = REPO_ROOT / "docs" / "platform" / "plugin_manifest.json"
DEFAULT_OPENAPI = REPO_ROOT / "docs" / "platform" / "openapi.json"
DEFAULT_OUTPUT = Path("/tmp/zhifutong_platform_setup_bundle.md")


def load_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{path} is invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError(f"{path} root must be a JSON object")
    return data


def resolve_repo_path(path_value: str) -> Path:
    path = Path(path_value)
    if path.is_absolute():
        raise RuntimeError(f"platform bundle paths must be repo-relative: {path_value}")
    resolved = (REPO_ROOT / path).resolve()
    repo_root = REPO_ROOT.resolve()
    if not resolved.is_relative_to(repo_root):
        raise RuntimeError(f"platform bundle path escapes repository: {path_value}")
    return resolved


def md_escape(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", "<br>")


def bullet_list(items: list[Any]) -> str:
    return "\n".join(f"- {item}" for item in items)


def fenced(value: object, language: str = "text") -> str:
    return f"```{language}\n{value}\n```"


def table(headers: list[str], rows: list[list[object]]) -> str:
    output = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        output.append("| " + " | ".join(md_escape(cell) for cell in row) + " |")
    return "\n".join(output)


def source_label(path: Path) -> str:
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(REPO_ROOT.resolve()))
    except ValueError:
        return str(resolved)


def required(value: object) -> str:
    return "必填" if value else "可选"


def render_plugin(plugin: dict[str, Any], config_plugin: dict[str, Any]) -> str:
    input_rows = [
        [
            item.get("name", ""),
            item.get("type", ""),
            item.get("location", ""),
            required(item.get("required")),
            item.get("source", ""),
        ]
        for item in plugin.get("inputs", [])
    ]
    output_rows = [
        [
            item.get("field", ""),
            item.get("variable", ""),
            item.get("type", ""),
            required(item.get("required")),
        ]
        for item in plugin.get("outputs", [])
    ]
    branch_rows = [
        [item.get("condition", ""), item.get("target", "")]
        for item in plugin.get("branch_hints", [])
    ]

    sections = [
        f"### {plugin.get('display_name', config_plugin.get('node_name', plugin.get('id')))}",
        "",
        f"- 插件 ID：`{plugin.get('id', '')}`",
        f"- 平台节点名：`{config_plugin.get('node_name', '')}`",
        f"- 请求：`{plugin.get('method', '')} {plugin.get('path', '')}`",
        f"- 内容类型：`{plugin.get('content_type', '')}`",
        f"- OpenAPI 导入：`{config_plugin.get('import', '')}`",
        f"- 成功条件：`{plugin.get('success_condition', '')}`",
        "",
        plugin.get("description", ""),
    ]
    if input_rows:
        sections.extend(["", "输入字段：", "", table(["字段", "类型", "位置", "要求", "来源"], input_rows)])
    if output_rows:
        sections.extend(["", "输出变量：", "", table(["响应字段", "平台变量", "类型", "要求"], output_rows)])
    if branch_rows:
        sections.extend(["", "分支建议：", "", table(["条件", "目标节点"], branch_rows)])
    if plugin.get("privacy"):
        sections.extend(["", "隐私边界：", "", bullet_list(plugin["privacy"])])
    return "\n".join(sections)


def render_plugins(config: dict[str, Any], manifest: dict[str, Any]) -> str:
    manifest_by_id = {item.get("id"): item for item in manifest.get("plugins", [])}
    sections: list[str] = [
        "## 5. 插件/API 节点",
        "",
        f"- Base URL 变量：`{manifest.get('base_url_variable', '')}`",
        "- 鉴权：平台 Secret 保存 `ZHIFUTONG_API_TOKEN`，文档、截图、日志和 Prompt 都不要粘贴真实 token。",
    ]
    for config_plugin in config.get("plugins", []):
        plugin_id = config_plugin.get("id")
        manifest_plugin = manifest_by_id.get(plugin_id)
        if not manifest_plugin:
            raise RuntimeError(f"plugin {plugin_id} missing from plugin manifest")
        sections.extend(["", render_plugin(manifest_plugin, config_plugin)])
    return "\n".join(sections)


def render_workflow(config: dict[str, Any]) -> str:
    workflow = config.get("workflow", {})
    intent_rows = [
        [
            item.get("id", ""),
            item.get("plugin_id", ""),
            item.get("code_block", ""),
            "; ".join(item.get("human_review_conditions", [])),
        ]
        for item in workflow.get("intents", [])
    ]
    return "\n".join(
        [
            "## 6. 工作流路由",
            "",
            f"- 起始节点：`{workflow.get('start_node', '')}`",
            "- 意图判断 Prompt：",
            "",
            fenced(workflow.get("intent_prompt", ""), "text"),
            "",
            table(["意图", "插件", "代码块", "人工复核条件"], intent_rows),
            "",
            "- 兜底消息：",
            "",
            fenced(workflow.get("fallback", {}).get("message", ""), "text"),
        ]
    )


def render_code_blocks(config: dict[str, Any]) -> str:
    sections = ["## 7. PHP 代码块", ""]
    for block in config.get("code_blocks", []):
        path_value = str(block.get("path", ""))
        if not path_value:
            raise RuntimeError(f"code block {block.get('id', '')} is missing path")
        block_path = resolve_repo_path(path_value)
        if not block_path.is_file():
            raise RuntimeError(f"code block file missing: {path_value}")
        text = block_path.read_text(encoding="utf-8").rstrip()
        if "<?php" not in text:
            raise RuntimeError(f"code block is not PHP: {path_value}")
        sections.extend(
            [
                f"### {block.get('id', '')}",
                "",
                f"- 用途：{block.get('purpose', '')}",
                f"- 源文件：`{path_value}`",
                "",
                fenced(text, "php"),
                "",
            ]
        )
    return "\n".join(sections).rstrip()


def render_openapi_summary(openapi: dict[str, Any]) -> str:
    paths = openapi.get("paths", {})
    rows: list[list[object]] = []
    if isinstance(paths, dict):
        for path, operations in sorted(paths.items()):
            if not isinstance(operations, dict):
                continue
            for method, operation in sorted(operations.items()):
                if not isinstance(operation, dict):
                    continue
                rows.append(
                    [
                        method.upper(),
                        path,
                        operation.get("operationId", ""),
                        operation.get("summary", ""),
                    ]
                )
    return "\n".join(
        [
            "## 8. OpenAPI 导入核对",
            "",
            f"- 标题：`{openapi.get('info', {}).get('title', '')}`",
            f"- 版本：`{openapi.get('info', {}).get('version', '')}`",
            "",
            table(["方法", "路径", "operationId", "说明"], rows),
        ]
    )


def render_acceptance(config: dict[str, Any]) -> str:
    acceptance = config.get("acceptance", {})
    rows = [[key, value] for key, value in acceptance.items()]
    return "\n".join(
        [
            "## 9. 校验与验收命令",
            "",
            table(["项目", "命令/文件"], rows),
            "",
            "最终交付前，`final_product_gate.py` 必须在真实平台证据和远程冒烟都通过后再运行。",
        ]
    )


def render_bundle(
    config: dict[str, Any],
    manifest: dict[str, Any],
    openapi: dict[str, Any],
    *,
    source_paths: list[Path],
) -> str:
    app = config.get("app", {})
    model = config.get("model", {})
    kb = config.get("knowledge_base", {})
    retrieval = kb.get("retrieval", {})

    source_lines = "\n".join(f"- `{source_label(path)}`" for path in source_paths)
    generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return "\n\n".join(
        [
            "# 智服通平台配置单页复制包",
            f"生成时间：`{generated_at}`",
            "本文件由仓库配置生成，用于在大工智能体平台逐项复制。请不要把真实 token、真实学生数据或未脱敏截图粘贴到本文档。",
            "来源文件：\n\n" + source_lines,
            "\n".join(
                [
                    "## 1. 应用基础信息",
                    "",
                    f"- 名称：{app.get('name', '')}",
                    f"- 平台入口：{app.get('platform_url', '')}",
                    f"- 发布范围：`{app.get('publish_scope', '')}`",
                    f"- 目标用户：{', '.join(app.get('target_users', []))}",
                    "- 描述：",
                    "",
                    fenced(app.get("description", ""), "text"),
                    "",
                    "- 开场白：",
                    "",
                    fenced(app.get("opening_message", ""), "text"),
                ]
            ),
            "\n".join(
                [
                    "## 2. 模型设置",
                    "",
                    f"- 推荐模型：{', '.join(model.get('recommended_models', []))}",
                    f"- 温度：`{model.get('temperature', '')}`",
                    "- 系统提示词：",
                    "",
                    fenced(model.get("system_prompt", ""), "text"),
                ]
            ),
            "\n".join(
                [
                    "## 3. 推荐问题",
                    "",
                    bullet_list(config.get("recommended_questions", [])),
                ]
            ),
            "\n".join(
                [
                    "## 4. 知识库设置",
                    "",
                    f"- 知识库名称：{kb.get('name', '')}",
                    "- 建议目录：",
                    "",
                    bullet_list(kb.get("folders", [])),
                    "",
                    "- 检索参数：",
                    "",
                    fenced(json.dumps(retrieval, ensure_ascii=False, indent=2), "json"),
                    "",
                    "- 资料质量规则：",
                    "",
                    bullet_list(kb.get("quality_rules", [])),
                ]
            ),
            render_plugins(config, manifest),
            render_workflow(config),
            render_code_blocks(config),
            render_openapi_summary(openapi),
            render_acceptance(config),
        ]
    ) + "\n"


def export_platform_setup_bundle(
    *,
    output_path: Path = DEFAULT_OUTPUT,
    config_path: Path = DEFAULT_CONFIG,
    plugin_manifest_path: Path = DEFAULT_PLUGIN_MANIFEST,
    openapi_path: Path = DEFAULT_OPENAPI,
) -> Path:
    config = load_json(config_path)
    manifest = load_json(plugin_manifest_path)
    openapi = load_json(openapi_path)
    source_paths = [config_path, plugin_manifest_path, openapi_path]
    source_paths.extend(resolve_repo_path(str(block.get("path", ""))) for block in config.get("code_blocks", []))

    output = render_bundle(config, manifest, openapi, source_paths=source_paths)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(output, encoding="utf-8")
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Export a single Zhifutong platform setup bundle.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--plugin-manifest", type=Path, default=DEFAULT_PLUGIN_MANIFEST)
    parser.add_argument("--openapi", type=Path, default=DEFAULT_OPENAPI)
    args = parser.parse_args()

    try:
        output_path = export_platform_setup_bundle(
            output_path=args.output,
            config_path=args.config,
            plugin_manifest_path=args.plugin_manifest,
            openapi_path=args.openapi,
        )
    except Exception as exc:
        print(f"platform setup bundle export failed: {exc}", file=sys.stderr)
        return 1

    print(f"Platform setup bundle written to {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
