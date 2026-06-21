# 智服通平台配置包

本文是 `docs/PLATFORM_CONFIGURATION_CHECKLIST.md` 的可复制素材版。配置人员可以从这里拿到智能体基础信息、系统提示词、推荐问题、知识库参数、插件节点、工作流路由和 PHP 代码块。

机器可读配置见：

```text
docs/platform/app_config.json
docs/platform/identity_gateway_contract.json
docs/platform/knowledge_base_manifest.json
```

如需生成单页复制包，运行：

```bash
cd excel_dify_project
./scripts/export_platform_setup_bundle.py --output /tmp/zhifutong_platform_setup_bundle.md
```

身份网关接入说明见 `docs/PLATFORM_IDENTITY_GATEWAY.md`，用于后续把平台或学校统一身份映射为签名角色、学院范围和资源范围。知识库目录、检索参数、资料治理和证据映射见 `docs/platform/knowledge_base_manifest.json`。

如需把单页复制包、任务清单、证据包起始文件、证据缺口报告、部署配置审计、身份接入契约和核心文档打包给平台配置人员，运行：

```bash
cd excel_dify_project
./scripts/prepare_platform_operator_pack.py --output-dir /tmp/zhifutong_platform_operator_pack --force
```

代码块素材见：

```text
docs/platform/code_blocks/extract_employment_summary.php
docs/platform/code_blocks/normalize_notice_metadata.php
docs/platform/code_blocks/decide_consult_handoff.php
```

## 1. 使用顺序

1. 在平台创建“智服通学生服务中心智能体”，复制 `app.name`、`app.description`、`app.opening_message`。
2. 可先运行 `export_platform_setup_bundle.py`，从单页 Markdown 复制基础信息、系统提示词、推荐问题、知识库、插件字段和代码块。
3. 平台配置人员也可以先运行 `prepare_platform_operator_pack.py`，从操作包的 `README.md` 开始逐项配置。
4. 在模型配置里复制 `model.system_prompt`，温度建议设为 `0.2`。
5. 配置 `recommended_questions` 的 6 个推荐问题。
6. 新建 `knowledge_base.name`，按 `knowledge_base.folders` 建目录，并按 `quality_rules` 清理资料。
7. 导入或手工配置 `plugins` 中的三个插件，字段以 `docs/platform/plugin_manifest.json` 和 `docs/platform/openapi.json` 为准。
8. 按 `workflow.intent_prompt` 建意图判断节点，按 `workflow.intents` 连接插件、代码块、人工复核和结束节点。
9. 将 `code_blocks` 对应 PHP 内容复制到平台代码块。若平台变量入口不是 `$inputs`，只需要把第一行 `$payload = $inputs ?? [];` 改成平台实际变量名。
10. 若平台或网关需要注入角色、学院范围和资源范围，按 `docs/PLATFORM_IDENTITY_GATEWAY.md` 和 `docs/platform/identity_gateway_contract.json` 配置签名身份上下文。
11. 后端部署到平台可访问地址后，先运行 `init_platform_evidence.py --backend-base-url <https-backend-url>` 生成本地证据包和截图清单。
12. 运行 `remote_platform_smoke.py` 验证真实 `base_url`，报告必须包含 `operational_surfaces_require_token`、`download_endpoint_requires_token`、`download_endpoint_allows_token`、`audit_events_requires_auditor`、`notice_sensitive_redaction` 和 `consult_sensitive_redaction`，证明 `/files`、`/docs`、`/redoc`、`/openapi.json`、实际生成文件 `/download/{filename}` 无 token 访问返回 `401/403`，同一下载入口带 token 返回 `200` 和有效 `xlsx` 文件，并证明 `/audit/events` 非审计身份返回 `401/403`、签名审计员只能读取脱敏明细、通知和咨询敏感输入响应不含敏感原值；通过后用 `record_remote_smoke_evidence.py` 归档到证据包。
13. 运行 `platform_evidence_report.py` 生成缺口报告，确认截图、验收用例和安全确认没有漏项。
14. 完成后运行 `excel_dify_project/scripts/validate_platform_setup.py`、`validate_identity_gateway_contract.py` 和 `platform_readiness.py` 做仓库侧校验。

## 2. 校验命令

```bash
cd excel_dify_project
./scripts/export_platform_setup_bundle.py --output /tmp/zhifutong_platform_setup_bundle.md
./scripts/prepare_platform_operator_pack.py --output-dir /tmp/zhifutong_platform_operator_pack --force
./scripts/validate_platform_setup.py
./scripts/validate_identity_gateway_contract.py
./scripts/validate_knowledge_base_manifest.py
./scripts/platform_readiness.py --output /tmp/zhifutong_platform_readiness.json
```

首次准备平台截图留证前运行：

```bash
cd excel_dify_project
export ZHIFUTONG_BACKEND_BASE_URL="<https-backend-url>"
./scripts/init_platform_evidence.py --backend-base-url "$ZHIFUTONG_BACKEND_BASE_URL"
./scripts/platform_evidence_report.py --evidence ../platform_evidence/evidence.json --output /tmp/zhifutong_platform_evidence_gap_report.md
```

远程后端已部署后运行：

```bash
./scripts/remote_platform_smoke.py \
  --base-url "$ZHIFUTONG_BACKEND_BASE_URL" \
  --token-env ZHIFUTONG_API_TOKEN \
  --identity-secret-env ZHIFUTONG_IDENTITY_CONTEXT_SECRET \
  --output /tmp/zhifutong_remote_smoke.json
./scripts/record_remote_smoke_evidence.py \
  --evidence ../platform_evidence/evidence.json \
  --remote-smoke /tmp/zhifutong_remote_smoke.json \
  --force
```

平台截图证据完成后再运行最终自检：

```bash
./scripts/platform_readiness.py \
  --evidence ../platform_evidence/evidence.json \
  --remote-smoke ../platform_evidence/reports/remote_smoke.json \
  --require-evidence \
  --require-remote-smoke \
  --require-clean \
  --output /tmp/zhifutong_platform_readiness_final.json
```

## 3. 安全边界

- `app_config.json` 只保存占位配置，不保存真实 API token。
- 插件鉴权必须使用平台 Secret。
- 远程冒烟命令通过环境变量传入 token，不把 token 写入 URL、文档或截图。
- 远程冒烟报告必须证明业务插件、运维入口、接口文档入口和生成文件下载入口都拒绝无 token 访问，并证明 `/audit/events` 需要审计身份且报告不归档审计事件正文，通知和咨询敏感输入响应不含敏感原值。
- 代码块只处理插件返回的汇总字段，不处理原始学生明细。
- 敏感信息、知识库未命中、质量风险和简报审核失败都必须进入人工复核或转人工节点。
