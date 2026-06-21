# 智服通参赛材料包

本文件是评审、答辩、演示和部署材料的统一入口。建议比赛提交时将本页作为 README 后的第一份阅读材料。

## 1. 评委阅读顺序

1. `docs/PLATFORM_AGENT_BUILD_GUIDE.md`：先看按大工智能体平台口径重新梳理后的应用形态、知识库、插件/API 和工作流。
2. `docs/PLATFORM_CONFIGURATION_CHECKLIST.md`：照着配置平台智能体、知识库、插件、工作流和团队权限。
3. `docs/PLATFORM_SETUP_PACKAGE.md`：复制智能体基础信息、系统提示词、推荐问题、知识库参数、工作流路由和代码块；也可用 `excel_dify_project/scripts/export_platform_setup_bundle.py` 生成单页复制包。
4. `docs/PLATFORM_OPERATOR_PACK.md`：生成给平台配置人员使用的离线操作包。
5. `docs/PLATFORM_ACCEPTANCE_EVIDENCE.md`：按证据模板整理平台截图、验收用例和安全确认，并用 `excel_dify_project/scripts/platform_evidence_report.py` 生成缺口报告。
6. `docs/PRODUCT_ACCEPTANCE_MATRIX.md`：按产品验收矩阵确认平台入口、知识库、插件、工作流、权限、安全和端到端任务形成闭环。
7. `docs/PLATFORM_READINESS.md`：运行平台产品自检，生成仓库侧和平台证据状态报告。
8. `docs/PLATFORM_REMOTE_SMOKE.md`：后端部署到平台可访问地址后，先做真实远程冒烟。
9. `docs/PLATFORM_IDENTITY_GATEWAY.md`：确认平台或可信网关注入角色、学院范围和资源范围的签名契约。
10. `docs/PLATFORM_TRAINING_ALIGNMENT.md`：确认仓库材料覆盖培训要求中的完整应用、四问、知识库、插件、代码块、工作流、调试发布和团队权限。
11. `docs/PLATFORM_PLUGIN_SPEC.md`：复制平台插件/API 节点的输入输出、分支和安全约束。
12. `docs/PROJECT_BRIEF.md`：看项目定位、痛点、方案和价值。
13. `docs/DEMO_SCRIPT.md`：了解 5 分钟现场演示怎么跑通。
14. `docs/PITCH_DECK_OUTLINE.md`：对齐 10-12 页答辩 PPT 内容。
15. `docs/DEFENSE_SCRIPT.md`：准备 8 分钟正式陈述和追问口径。
16. `docs/ARCHITECTURE.md`：查看 FastAPI、Dify、多智能体和安全边界。
17. `docs/SECURITY_BASELINE.md`：确认隐私保护、安全默认值和风险边界。
18. `docs/DEPLOYMENT.md`：确认本地、容器和公开部署方式。

## 2. 演示主线

演示建议以大工智能体平台为主界面，按“数据到材料到咨询”的顺序推进：

1. 打开平台中的“智服通学生服务中心智能体”。
2. 下载或载入脱敏样例就业 Excel。
3. 上传样例文件，平台调用就业数据分析插件，展示统计结果、质量评分、风险提醒和图表数据。
4. 展示统计 Excel 和就业简报 Word 下载链接。
5. 生成核查通知或催报通知。
6. 提问咨询场景，展示来源引用、转人工和敏感信息处理。
7. 说明平台权限只开放给团队成员，以及 API token、RBAC、审计日志和 Docker/CI 交付基础。

## 3. 材料清单

| 类型 | 文件 | 用途 |
| --- | --- | --- |
| 平台搭建指南 | `docs/PLATFORM_AGENT_BUILD_GUIDE.md` | 按大工智能体平台配置应用、知识库、插件和工作流 |
| 平台配置清单 | `docs/PLATFORM_CONFIGURATION_CHECKLIST.md` | 平台实际配置、验收和截图留证 |
| 平台配置包 | `docs/PLATFORM_SETUP_PACKAGE.md`、`docs/platform/app_config.json`、`docs/platform/code_blocks/`、`excel_dify_project/scripts/export_platform_setup_bundle.py` | 可复制到平台的智能体信息、提示词、推荐问题、工作流路由和代码块素材，可导出单页 Markdown |
| 平台操作包 | `docs/PLATFORM_OPERATOR_PACK.md`、`excel_dify_project/scripts/prepare_platform_operator_pack.py`、`excel_dify_project/scripts/validate_platform_operator_pack.py` | 汇总单页配置包、Markdown/JSON 任务清单、部署 profile 矩阵、证据包起始文件、证据缺口、部署审计、培训对齐和核心文档，并校验操作包清单、profile 覆盖、敏感值模式和 sha256 |
| 平台验收证据包 | `docs/PLATFORM_ACCEPTANCE_EVIDENCE.md`、`docs/platform/evidence_template.json`、`excel_dify_project/scripts/platform_evidence_report.py` | 收集并校验平台截图、端到端用例和安全确认，生成缺口报告 |
| 产品验收矩阵 | `docs/PRODUCT_ACCEPTANCE_MATRIX.md`、`docs/platform/product_acceptance_matrix.json`、`excel_dify_project/scripts/validate_product_acceptance_matrix.py` | 将平台证据、远程冒烟和自动化检查映射到端到端产品任务 |
| 平台产品自检 | `docs/PLATFORM_READINESS.md`、`excel_dify_project/scripts/platform_readiness.py` | 汇总材料、插件、工作流、API 冒烟、发布安全和平台证据状态 |
| 远程平台冒烟 | `docs/PLATFORM_REMOTE_SMOKE.md`、`excel_dify_project/scripts/remote_platform_smoke.py` | 用平台可访问的后端地址验证状态、审计明细、审计汇总、就业分析、通知生成、通知敏感输入脱敏、咨询问答、咨询敏感输入脱敏、运维/接口文档入口、生成文件下载入口鉴权和带 token xlsx 下载可用性 |
| 平台身份网关契约 | `docs/PLATFORM_IDENTITY_GATEWAY.md`、`docs/platform/identity_gateway_contract.json`、`excel_dify_project/scripts/validate_identity_gateway_contract.py` | 约定平台或可信网关如何签发角色、学院范围和资源范围，并校验契约与后端实现一致 |
| 平台知识库 manifest | `docs/platform/knowledge_base_manifest.json`、`docs/KNOWLEDGE_BASE_SETUP.md`、`excel_dify_project/scripts/validate_knowledge_base_manifest.py`、`excel_dify_project/scripts/sync_policies.py` | 约定知识库目录、资料治理、检索参数、证据映射和隐私要求，并生成官网政策来源同步计划 |
| 培训要求对齐 | `docs/PLATFORM_TRAINING_ALIGNMENT.md`、`docs/platform/training_alignment.json`、`excel_dify_project/scripts/validate_training_alignment.py` | 将培训材料要求映射到仓库证据，并纳入质量门禁 |
| 平台插件规格 | `docs/PLATFORM_PLUGIN_SPEC.md`、`docs/platform/plugin_manifest.json`、`docs/platform/openapi.json`、`excel_dify_project/scripts/validate_platform_contract.py` | 插件/API 节点字段、分支、manifest、OpenAPI 导入规格和真实 API 契约校验 |
| 项目说明 | `docs/PROJECT_BRIEF.md` | 提交评审、概括项目全貌 |
| 演示脚本 | `docs/DEMO_SCRIPT.md` | 5 分钟现场演示 |
| PPT 大纲 | `docs/PITCH_DECK_OUTLINE.md` | 制作答辩幻灯片 |
| 答辩稿 | `docs/DEFENSE_SCRIPT.md` | 8 分钟正式陈述 |
| 最终清单 | `docs/FINAL_DELIVERY_CHECKLIST.md` | 提交前核对 |
| 最终产品闸门 | `docs/FINAL_PRODUCT_GATE.md`、`excel_dify_project/scripts/final_product_gate.py`、`excel_dify_project/scripts/verify_release_package.py`、`excel_dify_project/scripts/verify_final_artifacts.py` | 真实证据、远程冒烟、release 完整性校验、token/secret 泄露扫描和 release 打包的一键最终门禁 |
| 交接说明 | `docs/HANDOVER.md` | 当前分支状态、验证命令和发布前必做 |
| 架构说明 | `docs/ARCHITECTURE.md` | 技术方案说明 |
| 部署说明 | `docs/DEPLOYMENT.md` | 本地和容器部署 |
| 安全基线 | `docs/SECURITY_BASELINE.md` | 隐私与安全边界 |
| 环境模板校验 | `excel_dify_project/scripts/validate_env_template.py` | 发布前检查 `.env.example` 变量完整性、安全默认值和空 secret 占位 |
| 部署配置审计 | `excel_dify_project/scripts/audit_deployment_config.py` | 公开演示或部署前检查 token、CORS、debug、原始明细导出、历史输出和审计配置 |
| 审计说明 | `docs/SECURITY_AUDIT.md` | 审计事件和留存 |
| API 契约 | `docs/API_CONTRACT.md` | Dify 与后端集成 |
| 错误码 | `docs/ERROR_CODES.md` | 错误响应说明 |
| Dify 蓝图 | `docs/dify/WORKFLOW_BLUEPRINT.md` | 多智能体编排说明 |
| Dify 变量 | `docs/dify/API_VARIABLES.md` | 节点输入输出字段 |

## 4. 建议提交包结构

可用以下命令生成默认交付包。脚本只打包白名单文件，并默认排除本地原始知识库材料、政策来源暂存材料、简报范文、日志、运行产物、本地配置和内部迭代过程材料：

```bash
cd excel_dify_project
./scripts/validate_training_alignment.py
./scripts/validate_product_acceptance_matrix.py
./scripts/validate_env_template.py
./scripts/validate_platform_contract.py
./scripts/validate_identity_gateway_contract.py
./scripts/validate_knowledge_base_manifest.py
./scripts/audit_deployment_config.py --profile public --env-file .env --output /tmp/zhifutong_deployment_config_audit.json
./scripts/export_platform_setup_bundle.py --output /tmp/zhifutong_platform_setup_bundle.md
./scripts/prepare_platform_operator_pack.py --output-dir /tmp/zhifutong_platform_operator_pack --force
./scripts/build_release_package.py
```

首次整理平台截图证据前，先生成本地证据包和截图清单：

```bash
cd excel_dify_project
export ZHIFUTONG_BACKEND_BASE_URL="<https-backend-url>"
./scripts/init_platform_evidence.py --backend-base-url "$ZHIFUTONG_BACKEND_BASE_URL"
./scripts/platform_evidence_report.py --evidence ../platform_evidence/evidence.json --output /tmp/zhifutong_platform_evidence_gap_report.md
```

平台截图证据经人工打码、远程冒烟通过并由脚本校验后，可作为可选附件加入交付包：

```bash
cd excel_dify_project
export ZHIFUTONG_BACKEND_BASE_URL="<https-backend-url>"
./scripts/platform_evidence_report.py --evidence ../platform_evidence/evidence.json --output /tmp/zhifutong_platform_evidence_gap_report.md --fail-on-incomplete
./scripts/validate_platform_evidence.py ../platform_evidence/evidence.json
./scripts/remote_platform_smoke.py --base-url "$ZHIFUTONG_BACKEND_BASE_URL" --token-env ZHIFUTONG_API_TOKEN --identity-secret-env ZHIFUTONG_IDENTITY_CONTEXT_SECRET --output /tmp/zhifutong_remote_smoke.json
./scripts/record_remote_smoke_evidence.py --evidence ../platform_evidence/evidence.json --remote-smoke /tmp/zhifutong_remote_smoke.json --force
./scripts/validate_platform_setup.py
./scripts/platform_readiness.py --evidence ../platform_evidence/evidence.json --remote-smoke ../platform_evidence/reports/remote_smoke.json --require-evidence --require-remote-smoke --require-clean --output /tmp/zhifutong_platform_readiness_final.json
./scripts/final_product_gate.py --evidence ../platform_evidence/evidence.json --remote-smoke ../platform_evidence/reports/remote_smoke.json --gate-output /tmp/zhifutong_final_product_gate.json
```

```text
yunliu-platform/
  README.md
  .env.example
  .github/dependabot.yml
  .github/workflows/python-ci.yml
  excel_dify_project/
    main.py
    requirements.txt
    requirements-dev.txt
    scripts/check.sh
    scripts/validate_env_template.py
    scripts/audit_deployment_config.py
    scripts/export_platform_setup_bundle.py
    scripts/prepare_platform_operator_pack.py
    scripts/platform_evidence_report.py
    scripts/record_remote_smoke_evidence.py
    sample_data/
    static/
    zhifutong/
    tests/
  docs/
    release_manifest.json
    PLATFORM_AGENT_BUILD_GUIDE.md
    PLATFORM_CONFIGURATION_CHECKLIST.md
    PLATFORM_SETUP_PACKAGE.md
    PLATFORM_OPERATOR_PACK.md
    PLATFORM_ACCEPTANCE_EVIDENCE.md
    PRODUCT_ACCEPTANCE_MATRIX.md
    PLATFORM_READINESS.md
    PLATFORM_REMOTE_SMOKE.md
    PLATFORM_TRAINING_ALIGNMENT.md
    FINAL_PRODUCT_GATE.md
    PLATFORM_PLUGIN_SPEC.md
    platform/
      app_config.json
      code_blocks/
      plugin_manifest.json
      openapi.json
      evidence_template.json
      training_alignment.json
      product_acceptance_matrix.json
    COMPETITION_PACKAGE.md
    PROJECT_BRIEF.md
    DEMO_SCRIPT.md
    PITCH_DECK_OUTLINE.md
    DEFENSE_SCRIPT.md
    FINAL_DELIVERY_CHECKLIST.md
    HANDOVER.md
    ARCHITECTURE.md
    SECURITY_BASELINE.md
    DEPLOYMENT.md
    dify/
```

## 5. 交付口径

- 这是一个运行在大工智能体平台上的学生服务中心多智能体办公应用，不是单点聊天机器人。
- 本仓库是平台智能体背后的 API 插件、知识库资料、工作流蓝图和安全测试支撑。
- 统计数字由确定性程序生成，LLM 不负责计算就业率。
- 平台工作流用于编排就业数据分析、咨询问答、材料生成和审核校验；`docs/dify/` 是可视化工作流蓝图参考。
- 脱敏样例用于演示，真实学生数据不应进入仓库或外部模型。
- 审计日志用于追踪行为，不记录原始个人信息。
- 默认 release 包不包含 `excel_dify_project/咨询/`、`excel_dify_project/简报/` 和 `excel_dify_project/0615.txt`；这些本地材料如需提交，必须先由业务负责人确认来源、版本、授权和脱敏状态。
