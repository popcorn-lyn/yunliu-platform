# 智服通当前交接说明

更新时间：2026-06-21

当前分支：`platform-agent-alignment`

## 1. 当前定位

智服通已经从本地 Excel/Dify 原型校准为“平台智能体应用 + API 插件支撑服务”：

- 大工智能体平台是老师和评委看到的主入口。
- 本仓库提供 FastAPI 插件、Vue 调试工作台、知识库资料、工作流蓝图、安全规则和测试门禁。
- 核心场景覆盖就业数据分析、数据质量体检、就业简报、通知生成、咨询问答、来源引用、人工复核和审计。

## 2. 已完成的产品化能力

- 平台交付材料：`docs/PLATFORM_AGENT_BUILD_GUIDE.md`、`docs/PLATFORM_CONFIGURATION_CHECKLIST.md`、`docs/PLATFORM_SETUP_PACKAGE.md`、`docs/PLATFORM_PLUGIN_SPEC.md`、`docs/platform/app_config.json`、`docs/platform/plugin_manifest.json`、`docs/platform/openapi.json`。
- 培训要求对齐：`docs/PLATFORM_TRAINING_ALIGNMENT.md` 和 `docs/platform/training_alignment.json` 将培训 PDF 中的完整应用、四问、知识库、插件、代码块、工作流、调试发布和团队权限要求映射到仓库证据；`scripts/validate_training_alignment.py` 已纳入本地门禁。
- 产品验收矩阵：`docs/PRODUCT_ACCEPTANCE_MATRIX.md` 和 `docs/platform/product_acceptance_matrix.json` 将培训要求、平台截图证据、插件、工作流、远程冒烟和自动检查映射到 11 个端到端产品验收场景，并校验最终用例包含 `agent.backend_base_url` 与归档远程冒烟 `base_url` 的对齐要求；`scripts/validate_product_acceptance_matrix.py` 已纳入本地门禁。
- 平台配置包：`docs/platform/app_config.json` 和 `docs/platform/code_blocks/` 提供可复制的系统提示词、推荐问题、知识库参数、工作流路由、PHP 代码块和验收命令链；`scripts/export_platform_setup_bundle.py` 可导出单页复制包，`scripts/validate_platform_setup.py` 可校验配置包一致性和证据初始化、远程冒烟归档、最终 readiness、最终闸门命令是否完整。
- 平台操作包：`scripts/prepare_platform_operator_pack.py` 可生成 `/tmp/zhifutong_platform_operator_pack`，汇总单页复制包、可勾选 Markdown 任务清单、机器可读 JSON 任务清单、readiness 上线行动清单、部署 profile 矩阵、身份网关契约、带当前提交号的证据包起始文件、证据缺口、部署审计、培训对齐、完整 API 契约、错误码总表、知识库说明、Dify 蓝图、答辩材料、release manifest、政策来源模板与真实来源清单和核心配置文档，便于真实平台配置人员按包操作。
- 平台知识库 manifest：`docs/platform/knowledge_base_manifest.json` 和 `scripts/validate_knowledge_base_manifest.py` 可校验知识库目录、检索参数、资料治理、证据映射和隐私要求与 `app_config.json`、证据模板一致；已纳入 `scripts/check.sh` 和 `platform_readiness.py`。
- 操作包完整性校验：`scripts/validate_platform_operator_pack.py` 可读取 `OPERATOR_PACK_MANIFEST.json`，核验操作包文件清单、sha256、`docs/API_CONTRACT.md`、`docs/ERROR_CODES.md`、`generated/operator_task_checklist.md`、`generated/operator_task_checklist.json`、`generated/readiness_action_plan.md`、`generated/readiness_action_plan.json`、`generated/deployment_profile_matrix.md`、`generated/deployment_profile_matrix.json` 和 `generated/platform_evidence_starter/evidence.json` 的任务 ID、profile 覆盖、证据引用、提交号、`agent.backend_base_url` 交接提示、随包文档和 `docs/...` 引用闭环，阻断缺失、篡改、未声明文件、敏感值混入，要求远程冒烟任务只接受 `overall_status=ready`、报告 `base_url` 对齐 `agent.backend_base_url`、不得把 `ready_with_warnings` 作为最终归档状态，并要求最终闸门任务在平台证据和远程冒烟 ready 前保持 `blocked`；已纳入 `scripts/check.sh` 和 `platform_readiness.py`。
- 平台验收证据：`docs/PLATFORM_ACCEPTANCE_EVIDENCE.md` 和 `docs/platform/evidence_template.json` 可规范截图、验收用例和安全确认，`scripts/platform_evidence_report.py` 可生成缺口报告，`scripts/validate_platform_evidence.py` 可在提交前校验。
- 证据隐私和真实性校验：`scripts/validate_platform_evidence.py` 会检查 evidence JSON、证据文件路径、文本证据文件内容和 PNG/JPEG/WebP 图片元数据中的明显 token、API key、手机号、身份证号和邮箱，要求 `agent.repo_commit` 匹配当前 Git HEAD，校验归档的 `reports/remote_smoke.json` 必须是 `overall_status=ready` 的远程冒烟报告，且 `remote_plugin_chain_and_final_gate` 备注必须包含该报告的 `generated_at` 和 sha256，并拒绝过小、低分辨率、占位文本、元数据含敏感字符串、缺少 PNG/JPEG/WebP 文件头或真实图像载荷的截图，以及 `.zip/.xlsx` 等不可直接扫描的证据附件；截图画面脱敏仍需人工确认。
- 远程冒烟证据归档：`scripts/record_remote_smoke_evidence.py` 可校验 `/tmp/zhifutong_remote_smoke.json`，并要求 `agent.repo_commit` 匹配当前 Git HEAD、报告 `base_url` 为真实 HTTPS 后端且不是 `example`/`placeholder`/`replace`/`your-*` 占位地址后归档到 `platform_evidence/reports/remote_smoke.json`，把 `remote_plugin_chain_and_final_gate` 用例标记为 `passed`，并在用例备注中记录报告 `generated_at` 和 sha256。
- 证据包初始化：`scripts/init_platform_evidence.py` 可生成被忽略的 `platform_evidence/evidence.json`、`screenshots/` 和截图清单，避免手工漏项。
- 平台产品自检：`docs/PLATFORM_READINESS.md` 和 `scripts/platform_readiness.py` 可生成材料、插件、工作流、API 冒烟、发布安全和平台证据状态报告。
- 远程平台冒烟：`docs/PLATFORM_REMOTE_SMOKE.md` 和 `scripts/remote_platform_smoke.py` 可用真实部署 `base_url` 验证远程 Vue 工作台、引用资源、审计明细、审计汇总和平台将调用的后端链路，报告不输出 token、身份密钥、签名 header 或审计事件正文。
- 远程冒烟契约：`validate_platform_evidence.py`、`platform_readiness.py`、`build_release_package.py` 和 `record_remote_smoke_evidence.py` 只接受最终归档 `overall_status=ready`，且 `generated_at` 必须是带时区且不能是未来时间的 ISO 时间，`base_url` 必须是绝对 HTTPS 真实后端地址、不能包含用户名、密码、查询参数、fragment、token、`example`/`placeholder`/`replace`/`your-*` 占位内容、本机名或回环地址；缺少 `frontend_app`、`frontend_assets`、三个插件、`protected_endpoints_require_token`、`operational_surfaces_require_token`、`download_endpoint_requires_token`、`download_endpoint_allows_token`、`audit_events_requires_auditor`、`audit_summary_requires_auditor`、`notice_sensitive_redaction`、`consult_sensitive_redaction`、其他必需检查项，`api_status` 未证明 API token 和签名身份上下文已启用、历史输出已隐藏、输出和审计留存配置有效或原始明细导出已关闭，三个插件无 token 访问未返回 401/403，`/files`、`/docs`、`/redoc`、`/openapi.json` 无 token 访问未返回 401/403，实际生成文件 `/download/{filename}` 无 token 访问未返回 401/403，后端返回的下载链接包含 query、fragment、凭证或 token，`download_endpoint_requires_token` 与 `download_endpoint_allows_token` 指向不同下载路径，同一下载入口带 token 未返回 200、非空且有效 xlsx 文件，审计明细未证明非审计身份拒绝、签名审计员只读脱敏明细且敏感发现数为 0，通知或咨询敏感输入未证明会脱敏且响应无敏感原值，审计汇总未证明非审计身份拒绝且签名审计员只读聚合统计，存在 warning 检查或包含 token/API key/私钥形态的远程冒烟报告都会被拒绝；`ready_with_warnings` 只能用于排查。
- 远程冒烟一致性：`platform_readiness.py` 最终自检和最终打包都会比对证据包内 `reports/remote_smoke.json` 与 `--remote-smoke` 传入报告的 sha256，防止证据包和最终归档报告不一致。
- 最终产品闸门：`docs/FINAL_PRODUCT_GATE.md` 和 `scripts/final_product_gate.py` 会在质量门禁、最终自检、真实政策来源 dry-run、release 包提交号对齐、token/secret 泄露扫描和证据包打包全部通过后才生成 release 包，并把 release 包路径、release 包 sha256、release metadata 摘要和证据包内的 `reports/remote_smoke.json` 一并归档；闸门报告写入命令输出尾部前会先做 token/API key 脱敏。
- 发布审批闸门：`/notice/generate`、`/notice/review`、`/brief/review` 和 `/brief/polish` 会返回 `publication_approval`；通知正文和元数据返回前会脱敏，模板回退、敏感信息脱敏、缺少人工确认或正文元数据不一致时不得进入正式发布。
- 交付包完整性校验：`scripts/verify_release_package.py` 会读取 release zip 内的 `RELEASE_CONTENTS.json`，可通过 `--manifest ../docs/release_manifest.json` 绑定仓库白名单，核验清单文件、证据附件和远程冒烟报告的 sha256 格式与取值，并复核 `package_name`、`package_root`、`version`、`git_commit`、`generated_at`、`file_count`、平台证据、远程冒烟元数据一致性、远程冒烟双归档 sha 一致性和 zip 路径安全性，阻断缺失、篡改、未声明文件、目录条目、加密条目、重复条目、非普通文件条目、不安全路径、未来时间、偏离 release manifest 或清单自相矛盾。
- 本地总门禁：`scripts/check.sh` 会实际生成 `/tmp/zhifutong_check_release.zip`，再运行 `verify_release_package.py --manifest ../docs/release_manifest.json` 和 `verify_final_artifacts.py`，确保当前白名单交付包可生成、清单和源文件一致且没有 token/secret 泄露。
- 部署配置审计：`scripts/audit_deployment_config.py` 可按 `local`、`public`、`platform` profile 检查 token、CORS、debug、原始明细导出、历史输出、审计和可信代理 header 配置；公开演示或部署前使用 `public` profile。
- 签名身份上下文：`ZHIFUTONG_IDENTITY_CONTEXT_SECRET` 可启用 `X-Zhifutong-Identity` + `X-Zhifutong-Identity-Signature` 验签，平台或可信网关可短期签发角色、学院范围和资源范围；`docs/PLATFORM_IDENTITY_GATEWAY.md` 和 `docs/platform/identity_gateway_contract.json` 记录接入契约，`scripts/validate_identity_gateway_contract.py` 可校验契约与后端角色、header 和 TTL 一致，`scripts/sign_identity_context.py` 可生成可验证 header，公开/平台部署审计会阻断缺少该密钥。
- 审计报表导出：`scripts/export_audit_report.py` 可从 JSONL 审计日志导出脱敏 Markdown/JSON 聚合报表，并标记拒绝类事件、5xx 和异常日志行；已纳入 `scripts/check.sh`。
- 官网政策来源治理：`scripts/validate_policy_sources.py` 会校验 `docs/policy_sources.template.json` 和可选的 `docs/policy_sources.json`，阻断 HTTP、占位域名、未授权来源、不受支持文件类型或缺少个人信息规则的来源；`scripts/sync_policies.py` 可生成 dry-run 同步计划，并在显式授权时抓取列表页、暂存候选政策文件到被忽略的 `policies/` 目录，等待人工复核后再入库；已纳入 `scripts/check.sh`、`platform_readiness.py` 和最终产品闸门，要求 `docs/policy_sources.json` 存在且 dry-run 状态为 `ready`。
- 环境模板校验：`scripts/validate_env_template.py` 可检查 `.env.example` 是否覆盖关键变量、安全默认值和空 secret 占位；已纳入 `scripts/check.sh`。
- 依赖固定校验：`scripts/validate_dependency_pins.py` 会检查 Python requirements 和前端 package/lock 的直接依赖版本固定；已纳入 `scripts/check.sh`。
- 依赖安全治理：`.github/dependabot.yml` 会按周跟踪 pip、npm 和 GitHub Actions 依赖更新；PR 上的 `dependency-review` job 会阻断 high 及以上严重度的新增依赖风险。
- 交付文档引用校验：`tests/test_ci_assets.py` 会扫描 `docs/` 下交付文档中的 `docs/...` 文件引用，除可选 `docs/policy_sources.json` 外，引用目标必须真实存在，避免最终材料出现断链。
- 前端构建产物校验：`scripts/validate_frontend_dist.py` 可检查 `frontend/dist/index.html`、JS/CSS/favicon 引用、`/app` 挂载路径和 Vite 开发标记；已纳入 `/readyz`、`scripts/check.sh` 和 `platform_readiness.py`。GitHub Actions 会运行 `npm run build` 并检查 `frontend/dist` 是否出现未提交漂移。
- 平台插件契约：`/excel/analyze`、`/notice/generate`、`/consult/ask` 均有 manifest 和真实 API 契约测试。
- 平台契约总校验：`scripts/validate_platform_contract.py` 可一键校验 `plugin_manifest.json`、`openapi.json`、公共错误 `error_code` 响应、OpenAPI 错误码枚举与 `docs/ERROR_CODES.md` 同步、真实 FastAPI 路由和脱敏样例响应，已纳入 `scripts/check.sh` 与 `platform_readiness.py`。
- Dify 工作流蓝图门禁：`scripts/validate_dify_workflow_blueprint.py` 可校验三个业务智能体、`api_base_url` 平台 HTTPS 后端默认值、HTTP 节点认证/超时/重试/输出映射、LLM 输入脱敏守卫、发布审批分支、人工复核路径和合成测试场景，已纳入 `scripts/check.sh` 与 `platform_readiness.py`。
- 输出文件授权登记：后端会把安全的输出文件元数据写入 `outputs/.generated_files_registry.json`，用于服务重启后恢复文件级资源范围；该文件位于 gitignored 的 `outputs/` 下，不含原始上传名或学生明细，并会自动裁剪已清理输出文件的授权记录。
- 安全默认值：`.env`、日志、`outputs/`、缓存和密钥默认不入库；新增 `scripts/preflight_release.py` 做发布前扫描。
- CI 触发范围：GitHub Actions `Zhifutong CI` 已覆盖 `main`、`lianghao` 和当前交付分支 `platform-agent-alignment` 的 push，以及所有 PR。
- 交付包生成：`docs/release_manifest.json` 与 `scripts/build_release_package.py` 可生成白名单 release 包，默认排除原始 `咨询/`、`简报/`、政策来源 staging 和本地运行产物。
- 公开部署加固：启用 API token 后，默认不信任客户端自传角色、资源范围和学院范围；只有 `ZHIFUTONG_TRUST_PROXY_HEADERS=1` 时才接受可信代理注入。
- 前端适配 token 部署：Vue 工作台可从 `api_token` 查询参数或浏览器存储读取 token，为 API 请求、接口文档和下载链接自动补鉴权。
- 数据质量修正：重复记录只基于可靠身份字段判断；“无/空”只在精确匹配时归为未登记，避免误伤“无就业意愿”“无单位就业”等状态。

## 3. 关键验证命令

在 `excel_dify_project/` 下运行：

```bash
./scripts/preflight_release.py
./scripts/check.sh
./scripts/validate_training_alignment.py
./scripts/validate_product_acceptance_matrix.py
./scripts/validate_env_template.py
./scripts/validate_frontend_dist.py
./scripts/audit_deployment_config.py --profile local --output /tmp/zhifutong_deployment_config_audit.json
./scripts/sign_identity_context.py --role auditor --ttl-minutes 5
./scripts/export_platform_setup_bundle.py --output /tmp/zhifutong_platform_setup_bundle.md
./scripts/prepare_platform_operator_pack.py --output-dir /tmp/zhifutong_platform_operator_pack --force
./scripts/validate_platform_operator_pack.py /tmp/zhifutong_platform_operator_pack
./scripts/validate_platform_setup.py
./scripts/validate_platform_contract.py
./scripts/validate_identity_gateway_contract.py
./scripts/validate_knowledge_base_manifest.py
./scripts/sync_policies.py --output /tmp/zhifutong_policy_sync_plan.json
./scripts/validate_dify_workflow_blueprint.py
export ZHIFUTONG_BACKEND_BASE_URL="<https-backend-url>"
./scripts/init_platform_evidence.py --output /tmp/zhifutong_evidence/evidence.json --backend-base-url "$ZHIFUTONG_BACKEND_BASE_URL"
./scripts/platform_evidence_report.py --evidence /tmp/zhifutong_evidence/evidence.json --output /tmp/zhifutong_platform_evidence_gap_report.md
./scripts/validate_platform_evidence.py ../docs/platform/evidence_template.json --allow-pending
./scripts/record_remote_smoke_evidence.py --help
./scripts/platform_readiness.py --output /tmp/zhifutong_platform_readiness.json --action-plan-output /tmp/zhifutong_platform_readiness_actions.md
./scripts/remote_platform_smoke.py --base-url "$ZHIFUTONG_BACKEND_BASE_URL" --token-env ZHIFUTONG_API_TOKEN --identity-secret-env ZHIFUTONG_IDENTITY_CONTEXT_SECRET --output /tmp/zhifutong_remote_smoke.json
./scripts/final_product_gate.py --help
./scripts/build_release_package.py --allow-dirty --dry-run
```

当前已验证：

- `./scripts/preflight_release.py` 通过。
- `./scripts/check.sh` 通过。
- `./scripts/validate_training_alignment.py` 通过。
- `./scripts/validate_product_acceptance_matrix.py` 通过。
- `./scripts/validate_env_template.py` 通过。
- `./scripts/validate_frontend_dist.py` 通过。
- `./scripts/audit_deployment_config.py --profile local --output /tmp/zhifutong_deployment_config_audit.json` 可生成本地部署配置审计报告；公开部署前需改用 `--profile public --env-file .env`，接入 `https://chat.dlut.edu.cn/` 前需改用 `--profile platform --env-file .env` 并确认 CORS origin 包含 `https://chat.dlut.edu.cn`。
- `./scripts/sign_identity_context.py --role auditor --ttl-minutes 5` 可在设置 `ZHIFUTONG_IDENTITY_CONTEXT_SECRET` 后生成短期签名身份 header。
- `./scripts/export_platform_setup_bundle.py --output /tmp/zhifutong_platform_setup_bundle.md` 可生成平台端单页复制包。
- `./scripts/prepare_platform_operator_pack.py --output-dir /tmp/zhifutong_platform_operator_pack --force` 可生成平台配置操作包，默认不含真实截图和真实 token，并包含 `generated/operator_task_checklist.md`、`generated/operator_task_checklist.json`、`generated/readiness_action_plan.md`、`generated/readiness_action_plan.json`、`generated/deployment_profile_matrix.md`、`generated/deployment_profile_matrix.json` 和 `generated/platform_evidence_starter/evidence.json`。
- `./scripts/validate_platform_operator_pack.py /tmp/zhifutong_platform_operator_pack` 通过。
- `./scripts/validate_platform_setup.py` 通过。
- `./scripts/validate_platform_contract.py` 通过。
- `./scripts/validate_identity_gateway_contract.py` 通过。
- `./scripts/validate_knowledge_base_manifest.py` 通过。
- `./scripts/sync_policies.py --output /tmp/zhifutong_policy_sync_plan.json` 可基于 `docs/policy_sources.json` 生成官网政策来源 dry-run 同步计划，当前状态应为 `ready`；模板 `template_only` 只用于排查，不得进入最终闸门。
- `./scripts/validate_dify_workflow_blueprint.py` 通过。
- `./scripts/init_platform_evidence.py --output /tmp/zhifutong_evidence/evidence.json --backend-base-url "$ZHIFUTONG_BACKEND_BASE_URL"` 可生成待填写证据包和截图清单，并预填平台插件实际调用的后端地址。
- `./scripts/platform_evidence_report.py --evidence /tmp/zhifutong_evidence/evidence.json --output /tmp/zhifutong_platform_evidence_gap_report.md` 可生成待补配置、验收用例和安全确认报告。
- `ZHIFUTONG_BACKEND_BASE_URL` 必须设置为平台可访问的真实 HTTPS 后端地址；证据初始化、真实运行、证据归档和最终打包前都会拒绝占位后端地址。
- `./scripts/record_remote_smoke_evidence.py --help` 可显示远程冒烟报告归档命令；真实远程冒烟完成后用它把报告写入证据包。
- `./scripts/build_release_package.py --allow-dirty --dry-run` 可列出默认交付包文件。
- `./scripts/platform_readiness.py --output /tmp/zhifutong_platform_readiness.json --action-plan-output /tmp/zhifutong_platform_readiness_actions.md` 可生成平台产品自检报告和 Markdown 上线行动清单；真实平台证据未填时状态为 `repo_ready_platform_pending`。
- `./scripts/remote_platform_smoke.py --help` 可显示远程平台冒烟命令；真实部署地址待平台接入前运行，再通过 `record_remote_smoke_evidence.py` 归档到 `platform_evidence/reports/remote_smoke.json`。
- `./scripts/final_product_gate.py --help` 可显示最终产品闸门命令；真实证据、真实政策来源和远程冒烟完成前不会生成最终 release 包。
- `pytest` 由 `./scripts/check.sh` 统一执行；提交前以实时命令输出为准，避免交接说明里的固定数字过期。
- `frontend` 可通过 `npm run build` 生成 `/app` 构建产物。

正式发布或提交包前，建议额外运行：

```bash
./scripts/preflight_release.py --require-clean
ZHIFUTONG_API_TOKEN=replace-with-a-real-secret \
ZHIFUTONG_IDENTITY_CONTEXT_SECRET=replace-with-a-real-32-char-plus-secret \
docker compose config
```

## 4. 演示入口

本地调试：

```bash
cd excel_dify_project
./start.sh
```

浏览器访问：

```text
http://127.0.0.1:8010
```

平台演示：

- 主入口应为 `https://chat.dlut.edu.cn/` 中创建的“智服通学生服务中心智能体”。
- 平台端照 `docs/PLATFORM_CONFIGURATION_CHECKLIST.md` 配置知识库、插件/API、工作流、推荐问题和团队权限。
- API 字段以 `docs/PLATFORM_PLUGIN_SPEC.md`、`docs/platform/plugin_manifest.json` 和 `docs/platform/openapi.json` 为准。
- 如需注入角色、学院范围和资源范围，按 `docs/PLATFORM_IDENTITY_GATEWAY.md` 与 `docs/platform/identity_gateway_contract.json` 接入签名身份上下文。

## 5. 发布前必须确认

- `git status --short` 为空。
- `./scripts/preflight_release.py --require-clean` 通过。
- `./scripts/check.sh` 通过。
- 后端部署后运行 `./scripts/remote_platform_smoke.py --base-url <https-backend-url> --token-env ZHIFUTONG_API_TOKEN --identity-secret-env ZHIFUTONG_IDENTITY_CONTEXT_SECRET` 通过，且报告包含 `frontend_app`、`frontend_assets`、`audit_events_requires_auditor` 与 `audit_summary_requires_auditor`。
- 最终 `platform_readiness.py` 必须同时携带 `--evidence`、`--remote-smoke`、`--require-evidence` 和 `--require-remote-smoke`。
- 平台权限只开放给团队成员。
- 只使用 `excel_dify_project/sample_data/` 下的脱敏样例做演示。
- 真实 token 只放在本地 `.env`、平台 Secret 或部署密钥管理中，不写入文档、截图、Prompt、日志或 Git。
- `ZHIFUTONG_EXPORT_RAW_DETAIL=0`，默认不导出原始学生明细。
- `ZHIFUTONG_TRUST_PROXY_HEADERS=0`，除非前面有可信身份代理剥离并重新注入授权上下文；平台/公开部署优先使用签名身份上下文。

## 6. 仍需人工完成

- 在大工智能体平台实际创建智能体并完成插件、知识库、工作流和推荐问题配置。
- 将后端部署到平台可访问地址，使用 `remote_platform_smoke.py` 完成真实远程冒烟。
- 使用脱敏样例完成一次平台端到端演示并截图留证。
- 将截图和用例结果填入 `platform_evidence/evidence.json`，运行 `scripts/validate_platform_evidence.py` 通过后再归档。
- 核对平台实际字段与 `docs/PLATFORM_PLUGIN_SPEC.md` 一致。
- 准备正式知识库资料，确认资料来源、版本和脱敏状态。
- 如需接入真实生产环境，继续接学校统一身份、正式角色生命周期、更细粒度资源授权和审计告警。
