# 智服通平台配置操作包

本文说明如何生成一个给平台配置人员使用的离线操作包。操作包把平台单页复制材料、可勾选任务清单、结构化任务清单、证据包起始文件、证据缺口报告、部署配置审计、部署 profile 矩阵、身份网关契约、知识库 manifest、培训要求对齐材料、插件规格和最终检查命令放到同一个目录，减少真实配置 `https://chat.dlut.edu.cn/` 时的漏项风险。

生成命令：

```bash
cd excel_dify_project
./scripts/prepare_platform_operator_pack.py \
  --output-dir /tmp/zhifutong_platform_operator_pack \
  --force
./scripts/validate_platform_operator_pack.py /tmp/zhifutong_platform_operator_pack
```

公开演示或部署前，可以指定部署 profile 和环境文件：

```bash
cd excel_dify_project
./scripts/prepare_platform_operator_pack.py \
  --output-dir /tmp/zhifutong_platform_operator_pack \
  --deployment-profile public \
  --env-file .env \
  --force
```

## 1. 输出内容

默认输出目录包含：

- `README.md`：给平台配置人员的操作顺序和最终命令。
- `OPERATOR_PACK_MANIFEST.json`：机器可读 manifest，记录生成时间、提交号、状态和文件清单。
- `generated/platform_setup_bundle.md`：可复制到平台的单页配置包。
- `generated/operator_task_checklist.md`：给平台配置人员勾选的 8 步任务清单。
- `generated/operator_task_checklist.json`：机器可读任务清单，拆解平台配置、知识库、插件、工作流、权限、远程冒烟、证据包和最终闸门，并列出对应证据文件和命令。
- `generated/readiness_action_plan.md`：从 `platform_readiness.py` 的 `next_actions` 生成的平台上线行动清单，列出部署 HTTPS 后端、远程冒烟、平台证据、归档和最终闸门的阻塞关系。
- `generated/readiness_action_plan.json`：机器可读上线行动清单，记录动作 ID、状态、负责人、命令、证据产物和阻塞依赖。
- `generated/platform_evidence_starter/evidence.json`：已写入当前仓库提交号的证据包起始文件，可复制为 `platform_evidence/evidence.json` 后回填真实截图、状态和 `agent.backend_base_url`。
- `generated/platform_evidence_starter/screenshot_manifest.md`：真实截图、`agent.backend_base_url` 和远程冒烟报告清单。
- `generated/platform_evidence_gap_report.md`：真实平台截图、验收用例和安全确认缺口。
- `generated/deployment_config_audit.json`：部署环境变量安全审计。
- `generated/deployment_profile_matrix.md`：给平台配置人员阅读的 `local`、`public`、`platform` 三种部署 profile 准入矩阵。
- `generated/deployment_profile_matrix.json`：机器可读 profile 矩阵，记录审计命令、通过条件、上线前必须修复项和重点审计项。
- `docs/PLATFORM_IDENTITY_GATEWAY.md`：平台或可信网关注入角色、学院范围和资源范围的接入说明。
- `docs/`：项目说明、架构、安全审计、平台配置清单、验收证据说明、远程冒烟说明、身份网关接入、培训要求对齐、插件规格、完整 API 契约、错误码总表、知识库说明、政策来源模板与真实来源清单、Dify 工作流蓝图、答辩材料、release manifest、部署说明和安全基线。
- `docs/platform/`：`app_config.json`、`plugin_manifest.json`、`openapi.json`、`identity_gateway_contract.json`、`knowledge_base_manifest.json`、`evidence_template.json`、`training_alignment.json`、`product_acceptance_matrix.json` 和 PHP 代码块。
- `OPERATOR_PACK_MANIFEST.json` 会记录生成文件、复制文件和 sha256；`validate_platform_operator_pack.py` 可复核缺失、篡改、未声明文件，以及随包文本中 `docs/...` 引用是否闭环。

## 2. 安全边界

操作包不生成假截图，不包含真实平台证据，不保存真实 API token。`deployment_config_audit.json` 只记录 token 是否配置、是否疑似占位、长度等摘要信息，不写 token 原值；`deployment_profile_matrix.json`、身份网关契约、知识库 manifest 和 Markdown 只列环境变量名称、审计命令、header 名称、目录/检索参数和安全准入要求，不记录 secret 值或私有资料。

如果 `platform_evidence/evidence.json` 尚未填写，操作包会基于 `docs/platform/evidence_template.json` 生成缺口报告，状态会是 `operator_action_required`。这表示仓库材料已准备好，但仍需要平台配置人员完成真实截图、远程冒烟和最终闸门。最终闸门任务在平台证据和远程冒烟达到 `ready` 前会保持 `blocked`，避免跳过前置证据直接打包。

## 3. 使用顺序

1. 打开 `README.md`。
2. 按 `generated/operator_task_checklist.md` 的 8 个任务逐项配置和留证；`generated/operator_task_checklist.json` 供脚本校验。
3. 查看 `generated/readiness_action_plan.md`，确认当前上线阻塞点、负责人、命令和证据产物；`generated/readiness_action_plan.json` 供脚本校验。
4. 从 `generated/platform_setup_bundle.md` 复制智能体基础信息、系统提示词、推荐问题、知识库、插件字段、工作流路由和 PHP 代码块。
5. 按 `docs/PRODUCT_ACCEPTANCE_MATRIX.md` 明确每个端到端验收场景要证明的业务闭环。
6. 把 `generated/platform_evidence_starter/evidence.json` 复制为 `platform_evidence/evidence.json`，再按 `generated/platform_evidence_starter/screenshot_manifest.md` 截图留证，并把 `agent.backend_base_url` 回填为平台插件/API 节点实际指向的 HTTPS 后端地址。
7. 按 `generated/platform_evidence_gap_report.md` 检查真实平台截图、验收用例和安全确认缺口。
8. 若要公开演示或部署，先阅读 `generated/deployment_profile_matrix.md`，再使用 `--deployment-profile public --env-file .env` 或 `--deployment-profile platform --env-file .env` 重新生成操作包，并确认 `generated/deployment_config_audit.json` 为 `ready`。
9. 后端部署并配置 `ZHIFUTONG_API_TOKEN`、`ZHIFUTONG_IDENTITY_CONTEXT_SECRET` 后运行 `remote_platform_smoke.py`，确认报告为 `overall_status=ready`，报告 `base_url` 必须等于证据包中的 `agent.backend_base_url`，不接受 `ready_with_warnings` 作为最终归档状态；报告还必须包含 `operational_surfaces_require_token`、`download_endpoint_requires_token`、`download_endpoint_allows_token`、`audit_events_requires_auditor`、`notice_sensitive_redaction` 和 `consult_sensitive_redaction`，且 `/files`、`/docs`、`/redoc`、`/openapi.json`、实际生成文件 `/download/{filename}` 无 token 访问返回 `401/403`，同一下载入口带 token 返回 `200` 和有效 `xlsx` 文件，`/audit/events` 非审计身份返回 `401/403`、签名审计员只能读取脱敏明细，通知和咨询敏感输入响应不含敏感原值，再用 `record_remote_smoke_evidence.py` 归档到证据包。
10. 证据和远程冒烟都完成后，最终闸门任务会从 `blocked` 变为可执行状态，再运行 `final_product_gate.py`。
