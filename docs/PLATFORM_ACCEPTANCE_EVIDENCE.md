# 智服通平台验收证据包

本文用于把大工智能体平台上的实际配置、端到端演示结果和截图留证收敛成一个可校验的证据包。它补齐 `docs/PLATFORM_CONFIGURATION_CHECKLIST.md` 的“做完以后如何证明”的部分。

## 1. 证据包位置

默认模板：

```text
docs/platform/evidence_template.json
```

现场配置完成后，建议复制到仓库外或被忽略目录：

```bash
cd excel_dify_project
export ZHIFUTONG_BACKEND_BASE_URL="<https-backend-url>"
./scripts/init_platform_evidence.py \
  --backend-base-url "$ZHIFUTONG_BACKEND_BASE_URL"
```

脚本会生成：

- `platform_evidence/evidence.json`
- `platform_evidence/screenshots/`
- `platform_evidence/reports/` 可用于保存脱敏后的远程冒烟报告等机器证据。
- `platform_evidence/screenshot_manifest.md`

`platform_evidence/` 已加入 `.gitignore`，避免把平台截图、成员列表或临时记录误提交。初始化脚本不会生成假的 PNG 截图；所有截图都必须来自真实平台页面。若确需提交截图或报告，必须先确认无 token、身份密钥、签名 header、手机号、学号、身份证号、邮箱、真实学生姓名和非公开材料。`validate_platform_evidence.py` 会扫描证据 JSON、证据文件路径、`.json/.md/.txt/.csv/.yaml/.log` 文本证据内容和 PNG/JPEG/WebP 图片元数据，校验归档的 `reports/remote_smoke.json` 必须是 `overall_status=ready`、`base_url` 为绝对 HTTPS 且不含凭证、token、本机名或回环地址、`api_status` 证明 API token 和签名身份上下文已启用、历史输出已隐藏、输出和审计留存配置有效且原始明细导出已关闭，并证明三个插件、`/files`、`/docs`、`/redoc`、`/openapi.json` 和实际生成文件 `/download/{filename}` 无 token 访问返回 401/403、同一下载入口带 token 返回 200 和有效 xlsx 文件、审计明细拒绝非审计身份且签名审计员只能读取脱敏明细且敏感发现数为 0、通知和咨询敏感输入都会脱敏且响应敏感发现数为 0、审计汇总拒绝非审计身份且签名审计员只能读取聚合统计的远程冒烟报告；同时拒绝过小、占位文本、缺少 PNG/JPEG/WebP 文件头或真实图像载荷、分辨率低于 640x360 或元数据含敏感字符串的截图；截图画面是否完全脱敏仍需人工确认。

截图和用例填写过程中，可以随时生成缺口报告：

```bash
cd excel_dify_project
./scripts/platform_evidence_report.py \
  --evidence ../platform_evidence/evidence.json \
  --output /tmp/zhifutong_platform_evidence_gap_report.md
```

缺口报告会列出配置证据、验收用例和安全确认的完成度；它不替代真实平台截图，只用于避免漏项。

## 2. 必填证据

配置证据至少覆盖：

- 智能体首页和名称。
- 推荐问题配置。
- 知识库目录和资料版本。
- 就业数据分析、通知生成、咨询问答三个插件配置。
- 工作流总览和分支。
- 团队成员权限设置。
- 问答日志和统计分析设置。

验收用例必须与 `docs/platform/product_acceptance_matrix.json` 的 11 个产品验收场景一致，至少覆盖：

- 平台入口、开场白、推荐问题和四问定义。
- 知识库质量、资料版本、检索参数和脱敏状态。
- 上传脱敏就业 Excel 后返回统计摘要、质量提醒、下载链接和人工复核信号。
- 就业数据质量风险复核，不把异常数据直接当最终结论发布。
- 生成学院核查通知，保留对象、截止时间和人工审核提示。
- 咨询问答命中知识库并展示来源。
- 知识库未命中时转人工，不编造政策。
- 输入敏感信息时提示脱敏，不复述原值。
- 参赛期间团队权限边界。
- 问答日志和统计分析仅展示脱敏摘要与聚合数据。
- 平台可访问后端地址的远程冒烟报告。

## 3. 校验命令

模板结构校验：

```bash
cd excel_dify_project
./scripts/validate_platform_evidence.py ../docs/platform/evidence_template.json --allow-pending
```

真实证据包校验：

```bash
cd excel_dify_project
./scripts/record_remote_smoke_evidence.py --evidence ../platform_evidence/evidence.json --remote-smoke /tmp/zhifutong_remote_smoke.json --force
./scripts/platform_evidence_report.py --evidence ../platform_evidence/evidence.json --output /tmp/zhifutong_platform_evidence_gap_report.md --fail-on-incomplete
./scripts/validate_platform_evidence.py ../platform_evidence/evidence.json
```

真实证据包必须满足：

- 所有必填配置项和验收用例状态为 `passed`。
- `agent.platform_url` 必须是 `https://chat.dlut.edu.cn` 域名下的真实平台地址，`agent.platform_app_id` 必须填写真实智能体 ID，`agent.backend_base_url` 必须填写平台插件/API 节点实际指向的 HTTPS 后端地址，`agent.configured_by` 必须填写真实配置负责人或团队标识且不能是占位值，`agent.configured_at` 必须是带时区且不能是未来时间的 ISO-8601 时间。
- `agent.repo_commit` 必须匹配当前 Git HEAD，避免用旧提交截图或远程报告证明新 release。
- 配置证据和验收用例的 `id` 不能重复，防止重复条目覆盖真实验收状态。
- `security_confirmations` 全部为 `true`。
- 每个证据文件路径为相对路径，文件真实存在，且不能逃逸证据包目录；截图放在 `screenshots/`，必须是实际 PNG/JPEG/WebP 截图，且图片元数据不能含 token、手机号、邮箱等敏感字符串；远程冒烟等机器证据可放在 `reports/`。最终证据附件只允许文本/JSON/YAML/CSV/Markdown 或 PNG/JPEG/WebP，不能引用 `.zip`、`.xlsx` 等不可直接扫描的二进制附件。
- `remote_plugin_chain_and_final_gate` 验收用例必须引用 `reports/remote_smoke.json`，且备注必须包含该归档报告的 `generated_at` 和 sha256，便于人工复核证据包引用的是哪一份远程冒烟报告；`agent.backend_base_url` 必须与该报告的 `base_url` 一致。该归档报告必须满足远程冒烟报告契约，且 `overall_status=ready`、`generated_at` 带时区且不能是未来时间、`base_url` 为绝对 HTTPS、无 warning 检查、`api_status` 证明 API token 与签名身份上下文已启用、历史输出已隐藏、输出和审计留存配置有效且原始明细导出已关闭、三个插件、`/files`、`/docs`、`/redoc`、`/openapi.json` 和实际生成文件 `/download/{filename}` 无 token 访问返回 401/403、后端返回的下载链接不含 query、fragment、凭证或 token、同一下载入口带 token 返回 200 和有效 xlsx 文件、审计明细拒绝非审计身份且签名审计员只能读取脱敏明细且敏感发现数为 0、通知和咨询敏感输入都会脱敏且响应敏感发现数为 0、审计汇总拒绝非审计身份且签名审计员只能读取聚合统计、必需检查项全部通过。
- JSON 备注、证据文件路径和文本证据内容中不能出现明显 token、API key、手机号、身份证号、邮箱等敏感内容。

## 4. 随交付包归档

默认 release 包不包含平台截图证据。人工确认截图和远程冒烟报告已脱敏后，可用以下命令把证据包作为可选附件加入 zip：

```bash
cd excel_dify_project
./scripts/build_release_package.py --evidence ../platform_evidence/evidence.json --remote-smoke ../platform_evidence/reports/remote_smoke.json
```

打包脚本只会收录 `evidence.json` 中引用的证据文件，不会把整个目录无差别塞进压缩包。
如果 `evidence.json` 引用了 `reports/remote_smoke.json`，`--remote-smoke` 必须传入同一份报告；打包脚本会比对 sha256，防止证据包和最终归档的远程冒烟报告不一致。

## 5. 与培训材料的对应关系

- 平台入口、推荐问题、知识库、插件、代码块和工作流对应培训材料的整体搭建路径。
- 权限证据对应“参赛期间只开放给本团队成员”。
- 11 个验收用例对应 `docs/PRODUCT_ACCEPTANCE_MATRIX.md`，用于证明平台入口、知识库、插件、代码块、工作流、权限、安全、日志统计和远程链路形成完整产品闭环。
