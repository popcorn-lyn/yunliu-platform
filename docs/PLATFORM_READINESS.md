# 智服通平台产品自检

本文用于在平台配置前后快速判断仓库侧是否已经具备“可交付产品”条件。它不替代真实平台配置和截图留证，而是把材料、插件契约、工作流蓝图、API 冒烟、发布安全和平台证据状态汇总成一份机器可读报告。

## 1. 仓库侧自检

在 `excel_dify_project/` 下运行：

```bash
./scripts/platform_readiness.py --output /tmp/zhifutong_platform_readiness.json
```

如果需要把下一步操作单独发给平台配置人员，可同时导出 Markdown 行动清单：

```bash
./scripts/platform_readiness.py \
  --output /tmp/zhifutong_platform_readiness.json \
  --action-plan-output /tmp/zhifutong_platform_readiness_actions.md
```

若仓库侧材料、API 插件和发布预检均通过，但尚未提供真实平台截图证据，报告的 `overall_status` 会是：

```text
repo_ready_platform_pending
```

这表示本地支撑能力就绪，仍需到 `https://chat.dlut.edu.cn/` 完成真实智能体、知识库、插件、工作流、推荐问题和团队权限配置。

若后端已经部署到平台可访问的 HTTPS 地址，先按 `docs/PLATFORM_REMOTE_SMOKE.md` 运行远程冒烟，确认平台将要调用的真实 `base_url` 可访问，再进入平台插件配置和截图留证。

报告会同时输出 `next_actions` 数组，作为当前状态下的可执行行动清单。每个动作包含：

- `id`：稳定动作 ID，例如 `deploy_backend_https`、`run_remote_smoke`、`complete_platform_evidence`、`archive_remote_smoke`、`run_final_readiness_and_gate`。
- `status`：`manual_required` 表示需要人工执行，`blocked` 表示依赖前置动作，`ready` 表示可以直接执行，`required` 表示必须先修复阻断项。
- `owner`：建议负责人。
- `commands`：可复制的本地命令，只引用环境变量名，不写入真实 token。
- `evidence_outputs`：该动作完成后应留下的报告、截图或证据文件。

`repo_ready_platform_pending` 时，应先部署平台可访问 HTTPS 后端，再跑真实远程冒烟，随后补齐平台截图证据、归档同一份远程冒烟报告，最后运行最终自检和产品闸门。若报告为 `failed`，`next_actions` 会优先给出 `repair_failed_checks`，不要跳过阻断项直接进入最终打包。

## 2. 平台证据完成后的最终自检

平台配置完成并按 `docs/PLATFORM_ACCEPTANCE_EVIDENCE.md` 填写 `platform_evidence/evidence.json` 后，运行：

```bash
./scripts/platform_readiness.py \
  --evidence ../platform_evidence/evidence.json \
  --remote-smoke ../platform_evidence/reports/remote_smoke.json \
  --require-evidence \
  --require-remote-smoke \
  --require-clean \
  --output /tmp/zhifutong_platform_readiness_final.json
```

最终自检会同时校验证据包内归档的 `reports/remote_smoke.json` 与 `--remote-smoke` 传入报告的 sha256 是否一致。必须达到 `overall_status=ready`，才表示仓库侧证据、远程后端链路和平台侧证据均已闭环。

## 3. 自检覆盖范围

- 交付材料是否齐全：平台搭建指南、配置清单、插件规格、OpenAPI、工作流蓝图、安全基线、部署说明等。
- 平台资产是否可读且可校验：配置包、插件 manifest、OpenAPI、工作流 JSON、证据模板和代码块素材。
- 前端交付产物是否自洽：`validate_frontend_dist.py` 会校验 `frontend/dist/index.html`、JS/CSS/favicon 引用、`/app` 挂载路径和 Vite 开发标记。
- 平台插件契约是否一致：`validate_platform_contract.py` 可校验插件 manifest、OpenAPI 导入规格、真实 FastAPI 路由和脱敏样例响应。
- 平台身份网关契约是否一致：`validate_identity_gateway_contract.py` 可校验 `identity_gateway_contract.json` 与后端角色、签名 header、TTL 限制和安全接入要求一致。
- 平台知识库 manifest 是否一致：`validate_knowledge_base_manifest.py` 可校验 `knowledge_base_manifest.json` 与 `app_config.json` 的目录、检索参数、资料规则、证据映射和隐私要求一致。
- 官网政策来源是否真实可用：`platform_readiness.py` 会对 `docs/policy_sources.json` 运行 `sync_policies.py` dry-run，要求状态为 `ready`，防止模板来源进入平台资产检查。
- Dify 工作流蓝图是否安全一致：`validate_dify_workflow_blueprint.py` 会校验三个业务智能体、HTTP 节点认证/超时/重试/输出映射、LLM 输入脱敏守卫、发布审批分支、人工复核路径和合成测试场景。
- 培训要求是否可追溯：`training_alignment.json` 将培训材料中的完整应用、四问、知识库、插件、代码块、工作流、调试发布和团队权限映射到仓库证据。
- 产品验收是否可追溯：`product_acceptance_matrix.json` 将平台入口、知识库、插件、代码块、工作流、权限、安全和端到端任务映射到平台证据和自动检查。
- 平台操作包是否可生成并复核：`prepare_platform_operator_pack.py` 可汇总单页复制包、Markdown/JSON 任务清单、readiness 上线行动清单、部署 profile 矩阵、带当前提交号的证据包起始文件、证据缺口、部署审计、培训对齐、知识库说明、Dify 蓝图和核心文档，`validate_platform_operator_pack.py` 可核验操作包清单、任务清单引用、readiness 行动清单、profile 覆盖、证据 starter、敏感值模式和 sha256。
- API 插件是否可跑：`/healthz`、`/readyz`、`/api/status`、`/demo/status`、脱敏样例下载、就业分析、通知生成、咨询命中、咨询未命中、敏感信息脱敏。
- 远程插件链路是否可验证：`remote_platform_smoke.py` 可用真实部署地址检查状态、`/audit/events` 审计明细、审计汇总、就业分析、通知生成、通知敏感输入脱敏、咨询问答、咨询敏感输入脱敏、`/files`、`/docs`、`/redoc`、`/openapi.json` 以及实际生成文件 `/download/{filename}` 无 token 访问拒绝，并验证同一下载入口带 token 返回有效 xlsx；自检会按最终产物扫描规则拒绝报告中的 token、API key、私钥形态或审计事件正文归档。
- 远程冒烟证据是否一致：最终自检会比对证据包内 `reports/remote_smoke.json` 与 `--remote-smoke` 传入报告，防止证据包和最终参数不是同一份报告。
- 发布安全是否通过：`preflight_release.py`、`validate_env_template.py` 和 Git 工作区状态。
- 环境模板是否安全：`validate_env_template.py` 可检查 `.env.example` 关键变量、安全默认值和空 secret 占位。
- 部署配置审计是否可执行：`audit_deployment_config.py` 可检查公开部署 token、CORS、debug、原始明细导出、历史输出、审计和可信代理 header 配置。
- 平台证据是否齐全：真实截图、验收用例、安全确认和证据文件存在性。
- 证据包脚手架是否可用：`init_platform_evidence.py` 可生成被忽略的本地证据目录和截图清单。

## 4. 报告口径

| 状态 | 含义 |
| --- | --- |
| `ready` | 仓库侧与平台证据均通过，可进入最终人工复核 |
| `repo_ready_platform_pending` | 仓库侧通过，真实平台配置、远程冒烟或截图证据仍待补齐 |
| `ready_with_warnings` | 核心能力通过，但存在非阻断提示 |
| `failed` | 存在阻断项，不能作为最终交付 |

报告不会写入真实 API token，也不会保存用户输入的敏感原值。
