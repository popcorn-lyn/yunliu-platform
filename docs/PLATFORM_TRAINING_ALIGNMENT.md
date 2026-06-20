# 智服通培训要求对齐矩阵

本文把《大连理工大学 2026 年智能体创新应用大赛》培训材料中的关键搭建要求，映射到本仓库可检查的交付物。它用于回答一个朴素但重要的问题：智服通是否真的按平台智能体产品来做，而不是只做了一个本地接口演示。

机器可读矩阵见：

```text
docs/platform/training_alignment.json
```

校验命令：

```bash
cd excel_dify_project
./scripts/validate_training_alignment.py
```

## 1. 要求来源

培训材料中的关键要求包括：

- 智能体是“大模型能力 + 应用层能力”的完整应用，不是单纯大模型问答。
- 搭建前先回答四问：谁来用、解决什么、输入什么、输出什么。
- 平台支持智能体创建、知识库配置、模型调用、插件接入、MCP 工具连接、工作流编排、调试发布。
- 大模型节点需要明确模型选择、输入变量、温度、角色设定、JSON 输出和回答边界。
- 知识库资料质量决定回答稳定性，旧版新版不能混放，个人隐私和敏感材料必须清理。
- 插件/API 节点要明确输入参数、输出参数和功能边界。
- PHP 代码块适合做字段提取、格式转换、条件判断和 JSON 输出。
- 工作流由多个节点组成，用选择器、插件、知识库、代码块和大模型串起业务流程。
- 参赛期间所有模块权限只开放给本团队成员。

## 2. 智服通映射

| 培训要求 | 智服通交付证据 |
| --- | --- |
| 完整智能体应用 | `docs/PLATFORM_AGENT_BUILD_GUIDE.md`、`docs/DEFENSE_SCRIPT.md` 明确平台智能体是主入口，本仓库是 API 插件和知识库支撑 |
| 四问定义 | `docs/PLATFORM_AGENT_BUILD_GUIDE.md` 给出谁来用、解决什么、输入什么、输出什么 |
| 平台主入口 | `docs/platform/app_config.json` 和 `docs/DEMO_SCRIPT.md` 指向 `https://chat.dlut.edu.cn/` |
| 大模型配置 | `docs/platform/app_config.json` 配置 DeepSeek-R1/Qwen3、温度和系统提示词边界 |
| 推荐问题 | `docs/platform/app_config.json` 和 `docs/PLATFORM_CONFIGURATION_CHECKLIST.md` 固化 6 个推荐问题 |
| 知识库质量 | `docs/platform/app_config.json`、`docs/PLATFORM_CONFIGURATION_CHECKLIST.md` 写明目录、检索参数和脱敏规则 |
| 插件/API | `docs/platform/plugin_manifest.json`、`docs/platform/openapi.json`、`docs/PLATFORM_PLUGIN_SPEC.md` 定义三个平台插件 |
| 代码块 | `docs/platform/code_blocks/` 提供 PHP 代码块，只处理摘要字段和分支判断 |
| 工作流 | `docs/platform/app_config.json`、`docs/dify/WORKFLOW_BLUEPRINT.md`、`docs/PLATFORM_CONFIGURATION_CHECKLIST.md` 描述意图判断和三条业务分支 |
| 调试发布 | `docs/PLATFORM_READINESS.md`、`docs/PLATFORM_REMOTE_SMOKE.md`、`docs/FINAL_PRODUCT_GATE.md` 形成仓库自检、远程冒烟和最终闸门 |
| 日志统计与安全运营 | `docs/SECURITY_AUDIT.md` 说明审计事件、角色和敏感信息最小化 |
| 团队权限 | `docs/platform/app_config.json`、`docs/PLATFORM_CONFIGURATION_CHECKLIST.md`、`docs/platform/evidence_template.json` 要求团队内发布和截图留证 |
| 平台证据 | `docs/PLATFORM_ACCEPTANCE_EVIDENCE.md`、`platform_evidence_report.py`、`final_product_gate.py` 防止用仓库文档冒充真实平台完成 |

## 3. 交付口径

`validate_training_alignment.py` 只证明仓库材料已经覆盖培训要求，不证明真实平台配置已经完成。最终交付仍必须提供：

- 真实平台智能体配置。
- 平台可访问后端的远程冒烟报告。
- `platform_evidence/evidence.json` 和脱敏截图。
- `final_product_gate.py` 通过后的 release 包。
