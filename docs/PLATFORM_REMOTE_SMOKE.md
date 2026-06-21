# 智服通远程平台冒烟

本文用于验证“平台能访问的后端地址”是否真的可用。它适合在后端部署到 HTTPS 域名或受控内网地址后、接入 `https://chat.dlut.edu.cn/` 平台前运行。

## 1. 运行命令

```bash
cd excel_dify_project
export ZHIFUTONG_BACKEND_BASE_URL="<https-backend-url>"
./scripts/remote_platform_smoke.py \
  --base-url "$ZHIFUTONG_BACKEND_BASE_URL" \
  --token-env ZHIFUTONG_API_TOKEN \
  --identity-secret-env ZHIFUTONG_IDENTITY_CONTEXT_SECRET \
  --output /tmp/zhifutong_remote_smoke.json
```

`ZHIFUTONG_BACKEND_BASE_URL` 必须设置为平台可访问的真实 HTTPS 后端地址；脚本、证据归档和最终打包都会拒绝 `example`、`placeholder`、`replace`、`your-*` 这类占位 `base_url`，以及 `localhost`、`127.0.0.1`、`::1`、`0.0.0.0` 等只能指向本机的地址。

脚本默认从 `ZHIFUTONG_API_TOKEN` 环境变量读取 API token，并从 `ZHIFUTONG_IDENTITY_CONTEXT_SECRET` 读取签名身份密钥，用于生成一次短期审计员身份 header；如需使用其他环境变量，分别传入 `--token-env <ENV_NAME>` 和 `--identity-secret-env <ENV_NAME>`。不要把真实 token、身份密钥或签名 header 写进命令行参数、文档或截图。

脚本会检查：

- `/healthz`
- `/readyz`
- `/app/` 和页面引用的前端资源
- `/api/status`
- `/demo/status`
- `/audit/events` 普通业务身份应返回 401/403，签名审计员身份应返回脱敏明细，报告只保存数量、状态码和敏感发现类型
- `/audit/summary` 普通业务身份应返回 401/403，签名审计员身份应返回聚合汇总
- `/excel/analyze`
- `/notice/generate`
- `/notice/generate` 合成手机号/学号输入应返回脱敏标记，响应中不应出现敏感原值
- `/consult/ask`
- `/consult/ask` 合成手机号/学号输入应返回脱敏标记，响应中不应出现敏感原值
- `/excel/analyze`、`/notice/generate`、`/consult/ask` 无 token 访问应返回 401/403
- `/files`、`/docs`、`/redoc`、`/openapi.json` 无 token 访问应返回 401/403
- `/excel/analyze` 返回的 `/download/{filename}` 生成文件下载入口无 token 访问应返回 401/403
- `/excel/analyze` 返回的同一 `/download/{filename}` 生成文件下载入口带 token 访问应返回 200 和有效 xlsx 文件

其中 `/readyz` 会确认样例数据、工作台构建、输出目录和审计日志目录就绪；`/app/` 会确认远程 Vue 工作台首页和 JS/CSS/favicon 等引用资源可访问；`/excel/analyze` 会上传仓库内置脱敏样例 `sample_data/employment_sample_anonymized.xlsx`。

## 2. 结果口径

| 状态 | 含义 |
| --- | --- |
| `ready` | 远程后端、Vue 工作台和三个平台插件冒烟通过 |
| `ready_with_warnings` | 远程后端可访问，但存在非阻断提示，例如公开地址不是 HTTPS |
| `failed` | 至少一个关键接口失败，暂不应接入平台 |

报告不会输出 API token，也不会保存原始敏感输入；若底层代理或网关把 Bearer token、`api_token`、`X-API-Token`、身份签名或个人标识回显到异常文本，`remote_platform_smoke.py` 会先脱敏再写入 `transport_error`。

归档到平台证据包或最终 release 包前，报告必须是 `overall_status=ready`，`generated_at` 必须是带时区且不能是未来时间的 ISO 时间，`base_url` 必须是绝对 HTTPS 真实后端地址且不能包含用户名、密码、查询参数、fragment、token、占位域名、本机名或回环地址，并包含且通过以下关键检查：`healthz`、`readyz`、`frontend_app`、`frontend_assets`、`api_status`、`demo_status`、`audit_events_requires_auditor`、`audit_summary_requires_auditor`、`employment_analyze`、`notice_generate`、`notice_sensitive_redaction`、`consult_ask`、`consult_sensitive_redaction`、`protected_endpoints_require_token`、`operational_surfaces_require_token`、`download_endpoint_requires_token`、`download_endpoint_allows_token`。其中 `api_status.details.api_auth_enabled` 和 `api_status.details.signed_identity_context_enabled` 必须为 `true`，`api_status.details.historical_outputs_exposed` 必须为 `false`，`api_status.details.output_ttl_hours` 必须在 `1..168`，`api_status.details.audit_retention_days` 必须在 `1..365`，`api_status.details.raw_detail_export_enabled` 必须为 `false`；`audit_events_requires_auditor.details` 必须证明身份密钥已配置、非审计身份访问 `/audit/events` 返回 `401/403`、签名审计员访问返回 `200`，且报告只记录 `limit`、`returned_count`、是否返回事件数组、`sensitive_finding_count=0` 和空的 `sensitive_finding_types`，不归档审计事件正文或敏感原值；`notice_sensitive_redaction.details` 与 `consult_sensitive_redaction.details` 必须证明合成手机号/学号输入触发脱敏，`redacted_fields` 至少包含 `phone` 和 `student_id`，响应敏感发现数为 0；`audit_summary_requires_auditor.details` 必须证明身份密钥已配置、非审计身份访问 `/audit/summary` 返回 `401/403`、签名审计员访问返回 `200`，且报告只记录聚合字段；`protected_endpoints_require_token.details.status_codes` 中三个插件的无 token 响应必须都是 `401` 或 `403`；`operational_surfaces_require_token.details.status_codes` 中 `/files`、`/docs`、`/redoc`、`/openapi.json` 的无 token 响应必须都是 `401` 或 `403`；`download_endpoint_requires_token.details` 必须证明实际生成文件 `/download/{filename}` 无 token 访问返回 `401` 或 `403`，且后端返回的下载链接必须是同源 `/download/` 路径，不能包含用户名、密码、查询参数、fragment 或 token，报告只保存该同源路径；`download_endpoint_allows_token.details` 必须证明同一下载路径带 token 返回 `200`、`byte_count` 大于 0 且 `xlsx_zip_header=true`，不归档文件内容。旧版报告即使显示 `overall_status=ready`，缺少 `generated_at`、缺少任一关键检查、存在 warning 检查、使用非 HTTPS 地址、使用占位或本机 `base_url`、未证明 API token 和签名身份已启用、未证明受保护插件、运维/接口文档入口或生成文件下载入口拒绝无 token 访问、返回带 query/fragment/凭证的下载链接、未证明生成文件带 token 可下载有效 xlsx、未证明审计明细和审计汇总都需要审计身份、未证明审计明细敏感发现数为 0、未证明通知或咨询敏感输入脱敏、未证明历史输出隐藏、未证明输出和审计留存配置有效或未证明原始明细导出已关闭，也会被最终闸门拒绝；`ready_with_warnings` 只能用于排查，修复后需重新冒烟。`platform_readiness.py` 和 `build_release_package.py` 会按最终产物扫描规则拒绝报告中的真实-looking token、API key 或私钥形态。

## 3. 与平台配置的关系

远程冒烟通过后，再把同一个 `base_url` 配入平台插件/API 节点，并在平台 Secret 中保存 `ZHIFUTONG_API_TOKEN` 和 `ZHIFUTONG_IDENTITY_CONTEXT_SECRET`。随后把远程冒烟报告归档进平台证据包：

```bash
./scripts/record_remote_smoke_evidence.py \
  --evidence ../platform_evidence/evidence.json \
  --remote-smoke /tmp/zhifutong_remote_smoke.json \
  --force
```

脚本会先校验远程冒烟报告结构、安全边界和 `agent.repo_commit` 是否匹配当前 Git HEAD，再复制到 `platform_evidence/reports/remote_smoke.json`，并把 `remote_plugin_chain_and_final_gate` 验收用例标记为 `passed`；如果 `agent.backend_base_url` 为空，脚本会写入报告中的 `base_url`，如果已填写但不一致则拒绝归档。用例备注会记录 `overall_status`、`generated_at`、检查数量、`base_url` 和报告 sha256，方便后续复核证据包引用的是哪一份远程冒烟报告。

最终产品自检需要读取本脚本输出的报告文件：

```bash
./scripts/platform_readiness.py \
  --evidence ../platform_evidence/evidence.json \
  --remote-smoke ../platform_evidence/reports/remote_smoke.json \
  --require-evidence \
  --require-remote-smoke \
  --require-clean \
  --output /tmp/zhifutong_platform_readiness_final.json
```
