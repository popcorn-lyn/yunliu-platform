# 智服通产品验收矩阵

本文把培训材料中的“完整智能体应用”要求落到可验收的产品场景。它不是新的平台配置说明，而是用于回答：配置完成后，怎样证明智服通已经形成可用、可控、可复核的产品闭环。

机器可读矩阵位于：

```text
docs/platform/product_acceptance_matrix.json
```

校验命令：

```bash
cd excel_dify_project
./scripts/validate_product_acceptance_matrix.py
```

## 1. 验收口径

产品验收矩阵要求每个场景同时说明：

- 负责角色和用户任务。
- 对应培训要求，包括四问、平台入口、知识库、插件、代码块、工作流、调试发布、日志统计和团队权限。
- 涉及的插件、工作流意图和输入样例。
- 用户应看到的结果。
- 隐私、安全和人工复核控制点。
- 对应的平台截图证据、远程冒烟或自动化检查。

这能避免只证明“页面配好了”，但没有证明“业务任务跑通”。

## 2. 必验场景

矩阵当前覆盖 11 个场景：

- 平台入口和四问定义。
- 知识库质量和脱敏检查。
- 就业数据分析正常路径。
- 就业数据质量风险复核。
- 通知生成和人工审核。
- 咨询问答命中知识库并展示来源。
- 咨询问答未命中转人工。
- 敏感输入脱敏。
- 团队权限边界。
- 问答日志和统计分析复核。
- 远程插件链路和最终产品闸门。

## 3. 与证据包的关系

`docs/platform/evidence_template.json` 使用同名 `acceptance_cases` 收集这 11 个场景的真实平台截图、远程冒烟报告和验收状态；`product_acceptance_matrix.json` 负责说明每个证据条目证明了哪个产品任务。

平台配置完成后，应按以下顺序运行：

```bash
cd excel_dify_project
export ZHIFUTONG_BACKEND_BASE_URL="<https-backend-url>"
./scripts/validate_product_acceptance_matrix.py
./scripts/init_platform_evidence.py --backend-base-url "$ZHIFUTONG_BACKEND_BASE_URL"
./scripts/remote_platform_smoke.py --base-url "$ZHIFUTONG_BACKEND_BASE_URL" --token-env ZHIFUTONG_API_TOKEN --identity-secret-env ZHIFUTONG_IDENTITY_CONTEXT_SECRET --output /tmp/zhifutong_remote_smoke.json
./scripts/record_remote_smoke_evidence.py --evidence ../platform_evidence/evidence.json --remote-smoke /tmp/zhifutong_remote_smoke.json --force
./scripts/platform_evidence_report.py --evidence ../platform_evidence/evidence.json --output /tmp/zhifutong_platform_evidence_gap_report.md --fail-on-incomplete
./scripts/validate_platform_evidence.py ../platform_evidence/evidence.json
./scripts/platform_readiness.py --evidence ../platform_evidence/evidence.json --remote-smoke ../platform_evidence/reports/remote_smoke.json --require-evidence --require-remote-smoke --require-clean
./scripts/final_product_gate.py --evidence ../platform_evidence/evidence.json --remote-smoke ../platform_evidence/reports/remote_smoke.json
```

## 4. 安全边界

- 矩阵只记录用例和证明路径，不记录真实 token、学生个人信息或平台成员明细。
- 截图必须先脱敏，再进入 `platform_evidence/`。
- 远程冒烟报告只保存 `base_url`、状态和检查结果，不保存 Bearer token。
- 证据包中的 `agent.backend_base_url` 必须与 `platform_evidence/reports/remote_smoke.json` 的 `base_url` 一致。
- 远程冒烟必须证明三个插件、`/files`、`/docs`、`/redoc`、`/openapi.json` 和实际生成文件 `/download/{filename}` 无 token 访问返回 401/403，同一下载入口带 token 返回 200 和有效 xlsx 文件，并证明 `/audit/events` 非审计身份返回 401/403、签名审计员只能读取脱敏明细且敏感发现数为 0，合成手机号/学号通知和咨询都会触发脱敏且响应敏感发现数为 0。
- 最终 zip 仍由 `verify_final_artifacts.py` 做 token/secret 泄露扫描。
