# 智服通最终交付检查清单

适用场景：比赛提交前、现场答辩前、部署交付前的最后核对。建议由主控智能体或项目负责人逐项确认。

## 1. 代码与分支

- 目标提交分支为 `platform-agent-alignment` 或合并后的参赛分支，所有参赛改动已经提交。
- 执行 `git status --short`，确认没有误提交的运行产物、日志、缓存、虚拟环境或真实学生数据。
- 执行 `scripts/preflight_release.py --require-clean`，确认追踪文件不含本地配置、运行产物、私钥或明显 token。
- 执行 `./scripts/validate_env_template.py`，确认 `.env.example` 没有真实密钥、危险默认值或缺失关键变量。
- 执行 `./scripts/validate_frontend_dist.py`，确认新版 Vue 工作台构建产物引用完整、路径挂载正确且未带 Vite 开发标记。
- 执行 `./scripts/check.sh`，确认本地质量门禁通过。
- 执行 `./scripts/validate_training_alignment.py`，确认仓库材料覆盖培训材料中的完整应用、四问、知识库、插件、代码块、工作流、调试发布和团队权限要求。
- 执行 `./scripts/validate_product_acceptance_matrix.py`，确认产品验收矩阵覆盖培训要求、平台证据、插件、工作流和端到端用例。
- 公开演示或部署前执行 `./scripts/audit_deployment_config.py --profile public --env-file .env --output /tmp/zhifutong_deployment_config_audit.json`；接入 `https://chat.dlut.edu.cn/` 前执行 `./scripts/audit_deployment_config.py --profile platform --env-file .env --output /tmp/zhifutong_deployment_config_audit.platform.json`，确认环境变量满足对应 profile 安全要求，且 `ZHIFUTONG_ALLOWED_ORIGINS` 包含 `https://chat.dlut.edu.cn`。
- 执行 `./scripts/export_platform_setup_bundle.py --output /tmp/zhifutong_platform_setup_bundle.md`，生成平台端复制材料单页包。
- 执行 `./scripts/prepare_platform_operator_pack.py --output-dir /tmp/zhifutong_platform_operator_pack --force`，生成平台配置人员操作包。
- 执行 `./scripts/validate_platform_operator_pack.py /tmp/zhifutong_platform_operator_pack`，确认操作包清单和 sha256 未缺失或被篡改。
- 执行 `./scripts/validate_platform_setup.py`，确认平台配置包和代码块素材与插件 manifest 一致。
- 执行 `./scripts/validate_platform_contract.py`，确认平台插件 manifest、OpenAPI、真实 FastAPI 路由和脱敏样例响应一致。
- 执行 `./scripts/validate_identity_gateway_contract.py`，确认身份网关契约与后端角色、签名 header 和 TTL 限制一致。
- 执行 `./scripts/validate_knowledge_base_manifest.py`，确认知识库目录、检索参数、资料治理和证据映射与平台配置一致。
- 执行 `./scripts/validate_dify_workflow_blueprint.py`，确认工作流蓝图的 HTTP 节点、LLM 脱敏守卫、发布审批和人工复核分支一致。
- 执行 `./scripts/platform_readiness.py --output /tmp/zhifutong_platform_readiness.json`，确认仓库侧材料、插件、工作流、API 冒烟和发布安全通过。
- 后端部署到平台可访问地址后，执行 `./scripts/remote_platform_smoke.py --base-url <https-backend-url> --token-env ZHIFUTONG_API_TOKEN --identity-secret-env ZHIFUTONG_IDENTITY_CONTEXT_SECRET --output /tmp/zhifutong_remote_smoke.json`，确认远程 Vue 工作台、引用资源、审计明细、审计汇总和插件链路可用，且报告必须为 `overall_status=ready`、`generated_at` 带时区且不能是未来时间，并证明 API token 与签名身份已启用、三个插件无 token 访问返回 401/403，`/files`、`/docs`、`/redoc`、`/openapi.json` 和实际生成文件 `/download/{filename}` 无 token 访问返回 401/403，后端返回的下载链接不含 query、fragment、凭证或 token，同一下载入口带 token 返回 200 和有效 xlsx 文件，非审计身份不能读取 `/audit/events` 和 `/audit/summary`，签名审计员只能读取脱敏明细和聚合统计，通知和咨询敏感输入响应不含敏感原值，历史输出已隐藏、输出和审计留存配置有效、原始明细导出已关闭。
- 平台配置前执行 `./scripts/init_platform_evidence.py --backend-base-url <https-backend-url>`，生成被忽略的本地证据包目录和截图清单。
- 真实证据包中 `agent.platform_url` 指向 `https://chat.dlut.edu.cn` 域名，`agent.platform_app_id` 已填写真实智能体 ID，`agent.backend_base_url` 与远程冒烟报告 `base_url` 一致，`agent.configured_at` 使用带时区且不能是未来时间的 ISO-8601 时间。
- 每次最终提交变更后，确认 `platform_evidence/evidence.json` 中的 `agent.repo_commit` 与当前 Git HEAD 一致。
- 远程冒烟通过后执行 `./scripts/record_remote_smoke_evidence.py --evidence ../platform_evidence/evidence.json --remote-smoke /tmp/zhifutong_remote_smoke.json --force`，把远程报告归档到 `platform_evidence/reports/remote_smoke.json` 并更新对应验收用例。
- 平台截图填写过程中执行 `./scripts/platform_evidence_report.py --evidence ../platform_evidence/evidence.json --output /tmp/zhifutong_platform_evidence_gap_report.md`，核对配置证据、验收用例和安全确认缺口。
- 复核 `docs/policy_sources.json` 中的真实 HTTPS 政策来源后执行 `./scripts/sync_policies.py --sources ../docs/policy_sources.json --output /tmp/zhifutong_policy_sync_final.json`，确认状态为 `ready`；模板 `template_only` 状态不得进入最终闸门。
- 平台证据和远程冒烟都完成后，先执行 `./scripts/platform_readiness.py --evidence ../platform_evidence/evidence.json --remote-smoke ../platform_evidence/reports/remote_smoke.json --require-evidence --require-remote-smoke --require-clean --output /tmp/zhifutong_platform_readiness_final.json`，确认归档报告与 `--remote-smoke` 是同一份；再执行 `./scripts/final_product_gate.py --evidence ../platform_evidence/evidence.json --remote-smoke ../platform_evidence/reports/remote_smoke.json`，只在 `overall_status=ready` 时生成最终 release 包。
- 最终闸门会自动运行 `verify_final_artifacts.py`，确认 zip、证据和远程冒烟报告中没有真实 token/secret 泄露；闸门报告中的命令输出尾部会先脱敏再归档。
- 最终闸门会自动运行 `verify_release_package.py`，确认 zip 内文件清单和 sha256 与 `RELEASE_CONTENTS.json` 一致。
- 如需要提交压缩包，执行 `./scripts/build_release_package.py`，并确认 `release/` 下生成的包不含原始 `咨询/`、`简报/` 或本地运行产物。
- 如需要提交平台截图证据和远程冒烟报告，先执行 `./scripts/validate_platform_evidence.py ../platform_evidence/evidence.json`，校验证据 JSON、文本证据内容、证据文件路径、截图文件形态、图片元数据、附件类型和证据包内 `reports/remote_smoke.json` 的远程冒烟契约，再用 `./scripts/build_release_package.py --evidence ../platform_evidence/evidence.json --remote-smoke ../platform_evidence/reports/remote_smoke.json` 打包；`--remote-smoke` 必须与证据包内 `reports/remote_smoke.json` 是同一份报告。
- 如使用 GitHub Actions，确认 `Zhifutong CI` 在目标分支通过。
- 保留 `main.py`、`mainback.py` 兼容入口，核心实现位于 `excel_dify_project/zhifutong/`。

## 2. 平台智能体配置

- 已在 `https://chat.dlut.edu.cn/` 创建“智服通学生服务中心智能体”。
- 已按 `docs/PLATFORM_AGENT_BUILD_GUIDE.md` 回答清楚四个问题：谁来用、解决什么、输入什么、输出什么。
- 已按 `docs/PLATFORM_CONFIGURATION_CHECKLIST.md` 完成平台配置、验收和截图留证。
- 已按 `docs/PLATFORM_SETUP_PACKAGE.md` 复制并校验平台配置包、推荐问题、系统提示词、工作流路由和代码块；优先使用 `export_platform_setup_bundle.py` 生成的单页复制包。
- 已按 `docs/PLATFORM_ACCEPTANCE_EVIDENCE.md` 整理并校验平台验收证据包。
- 已按 `docs/PLATFORM_READINESS.md` 生成最终平台产品自检报告，且 `overall_status=ready`。
- 已按 `docs/PLATFORM_REMOTE_SMOKE.md` 使用平台可访问后端地址完成远程冒烟。
- 已按 `docs/PLATFORM_IDENTITY_GATEWAY.md` 配置或确认平台身份网关契约；如暂不接入统一身份，已保持 `ZHIFUTONG_TRUST_PROXY_HEADERS=0` 并只使用平台 Secret 中的 token。
- 已按 `docs/PLATFORM_PLUGIN_SPEC.md` 配置三个插件/API 节点，字段名与 manifest 一致。
- 已上传脱敏且版本清晰的知识库资料，旧版和新版政策不混放。
- 已配置就业数据分析、通知生成、咨询问答三个插件/API 节点或等价能力。
- 已配置意图判断、就业分析、通知生成、咨询问答、发布审批和人工复核分支。
- 已配置推荐问题，覆盖就业统计、核查通知、催报通知、三方协议、推荐表和数据质量风险。
- 已完成团队权限设置：参赛期间所有模块只开放给本团队成员。
- 已用脱敏样例完成一次平台端到端演示。

## 3. 启动与部署

- 本地演示可使用 `start.bat` 或 `start.sh` 启动。
- macOS/Linux 建议在 `excel_dify_project/` 下执行：

```bash
./scripts/check.sh
./start.sh
```

- Docker 演示前先配置 `ZHIFUTONG_API_TOKEN`，再执行：

```bash
docker compose up --build
```

- 公开部署必须检查：
  - `ZHIFUTONG_API_TOKEN` 已设置为强随机值。
  - `ZHIFUTONG_ALLOWED_ORIGINS` 不使用 `*`。
  - `ZHIFUTONG_EXPORT_RAW_DETAIL` 保持关闭或只在确认脱敏后开启。
  - `ZHIFUTONG_AUDIT_RETENTION_DAYS` 符合本地留存要求。
  - 输出目录和日志目录使用受控卷或受控路径。

## 4. 演示数据与隐私

- 现场演示只使用 `excel_dify_project/sample_data/` 下的脱敏样例。
- 不上传真实学生就业明细、身份证号、手机号、学号、邮箱或原始咨询记录。
- 演示下载文件只展示统计表、质量报告、脱敏明细和简报结果。
- 审计查询只展示事件、状态、计数、文件短哈希、actor 和敏感类型。
- 咨询问答演示时优先使用合成问题，避免输入真实学生个人信息。

## 5. 参赛材料

- 平台搭建指南：`docs/PLATFORM_AGENT_BUILD_GUIDE.md`
- 平台配置清单：`docs/PLATFORM_CONFIGURATION_CHECKLIST.md`
- 平台配置包：`docs/PLATFORM_SETUP_PACKAGE.md`、`docs/platform/app_config.json`、`docs/platform/code_blocks/`、`excel_dify_project/scripts/export_platform_setup_bundle.py`
- 平台身份网关契约：`docs/PLATFORM_IDENTITY_GATEWAY.md`、`docs/platform/identity_gateway_contract.json`、`excel_dify_project/scripts/validate_identity_gateway_contract.py`
- 平台知识库 manifest：`docs/platform/knowledge_base_manifest.json`、`docs/KNOWLEDGE_BASE_SETUP.md`、`excel_dify_project/scripts/validate_knowledge_base_manifest.py`
- 平台操作包：`docs/PLATFORM_OPERATOR_PACK.md`、`excel_dify_project/scripts/prepare_platform_operator_pack.py`
- 平台操作包校验：`excel_dify_project/scripts/validate_platform_operator_pack.py`，包括 `generated/operator_task_checklist.md`、`generated/operator_task_checklist.json`、`generated/readiness_action_plan.md`、`generated/readiness_action_plan.json`、`generated/deployment_profile_matrix.md`、`generated/deployment_profile_matrix.json` 和 `generated/platform_evidence_starter/evidence.json`
- 平台验收证据包：`docs/PLATFORM_ACCEPTANCE_EVIDENCE.md`、`docs/platform/evidence_template.json`、`excel_dify_project/scripts/platform_evidence_report.py`
- 平台产品自检：`docs/PLATFORM_READINESS.md`
- 产品验收矩阵：`docs/PRODUCT_ACCEPTANCE_MATRIX.md`、`docs/platform/product_acceptance_matrix.json`、`excel_dify_project/scripts/validate_product_acceptance_matrix.py`
- 远程平台冒烟：`docs/PLATFORM_REMOTE_SMOKE.md`、`excel_dify_project/scripts/record_remote_smoke_evidence.py`
- 培训要求对齐：`docs/PLATFORM_TRAINING_ALIGNMENT.md`、`docs/platform/training_alignment.json`
- 最终产品闸门：`docs/FINAL_PRODUCT_GATE.md`
- 平台插件规格：`docs/PLATFORM_PLUGIN_SPEC.md`
- 平台插件 manifest：`docs/platform/plugin_manifest.json`
- 平台插件 OpenAPI：`docs/platform/openapi.json`
- 平台插件契约校验：`excel_dify_project/scripts/validate_platform_contract.py`
- Dify 工作流蓝图门禁：`excel_dify_project/scripts/validate_dify_workflow_blueprint.py`
- 交付包白名单：`docs/release_manifest.json`
- 交付包完整性校验：`excel_dify_project/scripts/verify_release_package.py`
- 环境模板校验：`excel_dify_project/scripts/validate_env_template.py`
- 前端构建产物校验：`excel_dify_project/scripts/validate_frontend_dist.py`
- 项目简介：`docs/PROJECT_BRIEF.md`
- 5 分钟演示脚本：`docs/DEMO_SCRIPT.md`
- 答辩 PPT 大纲：`docs/PITCH_DECK_OUTLINE.md`
- 8 分钟答辩稿：`docs/DEFENSE_SCRIPT.md`
- 参赛材料索引：`docs/COMPETITION_PACKAGE.md`
- 交接说明：`docs/HANDOVER.md`
- 技术架构说明：`docs/ARCHITECTURE.md`
- API 契约：`docs/API_CONTRACT.md`
- 错误码：`docs/ERROR_CODES.md`
- 安全基线：`docs/SECURITY_BASELINE.md`
- 部署配置审计：`excel_dify_project/scripts/audit_deployment_config.py`
- 审计说明：`docs/SECURITY_AUDIT.md`
- 部署说明：`docs/DEPLOYMENT.md`
- Dify 工作流蓝图：`docs/dify/WORKFLOW_BLUEPRINT.md`
- Dify API 变量：`docs/dify/API_VARIABLES.md`

## 6. 现场验收命令

建议现场前至少跑一次：

```bash
cd excel_dify_project
./scripts/preflight_release.py --require-clean
./scripts/validate_env_template.py
./scripts/validate_frontend_dist.py
./scripts/check.sh
./scripts/validate_training_alignment.py
./scripts/validate_product_acceptance_matrix.py
./scripts/audit_deployment_config.py --profile public --env-file .env --output /tmp/zhifutong_deployment_config_audit.json
./scripts/export_platform_setup_bundle.py --output /tmp/zhifutong_platform_setup_bundle.md
./scripts/prepare_platform_operator_pack.py --output-dir /tmp/zhifutong_platform_operator_pack --force
./scripts/platform_evidence_report.py --output /tmp/zhifutong_platform_evidence_gap_report.md
./scripts/validate_platform_setup.py
./scripts/validate_platform_contract.py
./scripts/validate_identity_gateway_contract.py
./scripts/validate_knowledge_base_manifest.py
./scripts/validate_dify_workflow_blueprint.py
./scripts/platform_readiness.py --output /tmp/zhifutong_platform_readiness.json
export ZHIFUTONG_BACKEND_BASE_URL="<https-backend-url>"
./scripts/remote_platform_smoke.py --base-url "$ZHIFUTONG_BACKEND_BASE_URL" --token-env ZHIFUTONG_API_TOKEN --identity-secret-env ZHIFUTONG_IDENTITY_CONTEXT_SECRET --output /tmp/zhifutong_remote_smoke.json
./scripts/build_release_package.py
docker compose config
```

平台截图证据和远程冒烟完成后，再额外运行：

```bash
cd excel_dify_project
./scripts/record_remote_smoke_evidence.py --evidence ../platform_evidence/evidence.json --remote-smoke /tmp/zhifutong_remote_smoke.json --force
./scripts/platform_evidence_report.py --evidence ../platform_evidence/evidence.json --output /tmp/zhifutong_platform_evidence_gap_report.md --fail-on-incomplete
./scripts/validate_platform_evidence.py ../platform_evidence/evidence.json
./scripts/platform_readiness.py --evidence ../platform_evidence/evidence.json --remote-smoke ../platform_evidence/reports/remote_smoke.json --require-evidence --require-remote-smoke --require-clean --output /tmp/zhifutong_platform_readiness_final.json
./scripts/final_product_gate.py --evidence ../platform_evidence/evidence.json --remote-smoke ../platform_evidence/reports/remote_smoke.json --gate-output /tmp/zhifutong_final_product_gate.json
```

如不使用 Docker，可用浏览器访问本地服务并检查：

- `/healthz` 返回存活状态，`/readyz` 返回就绪状态，`/app/` 和页面引用资源可访问。
- `/api/status` 返回服务状态。
- `/demo/status` 返回演示能力状态。
- `/sample-data/employment.xlsx` 可下载脱敏样例。
- `/excel/analyze`、`/notice/generate`、`/consult/ask`、`/files`、`/docs`、`/redoc`、`/openapi.json` 和 `/download/{filename}` 未携带 token 时在公开配置下返回 401/403，`/download/{filename}` 带 token 可返回有效 xlsx 文件，`/audit/events` 和 `/audit/summary` 带 token 但无审计身份时返回 401/403。
- `/audit/events` 仅 `admin` 或 `auditor` 角色可访问。
- `tests/test_platform_plugin_contract.py` 通过，证明平台 manifest 字段与真实 API 响应一致。

## 7. 答辩前口径

- 定位：运行在大工智能体平台上的学生服务中心多智能体办公应用。
- 仓库角色：提供平台智能体背后的 API 插件、知识库资料、工作流蓝图、安全规则和本地调试台。
- 核心闭环：就业数据统计、质量审核、简报通知、咨询问答、安全审计。
- 技术边界：程序负责确定性统计，大模型负责表达与交互，老师保留最终审核权。
- 安全边界：原始学生数据默认不进入外部 LLM，不进 Git，不进入审计响应。
- 创新点：多智能体责任拆分、可引用咨询问答、数据质量体检、仓库化 Dify 蓝图、默认隐私保护。

## 8. 仍待生产化

- 接入学校统一身份系统和正式角色生命周期。
- 将已实现的签名身份上下文扩展到学校身份源，完善学院、批次、文件、审计范围等资源级授权。
- 将离线审计报表脚本接入生产定时任务和通知渠道。
- 在 GitHub 仓库设置中确认 Dependabot alerts / security updates 已开启，并持续处理依赖安全告警。
- 接入真实 Dify 环境并完成线上 Workflow 导入验证。
- 建立真实资料库的脱敏、授权和更新流程。
