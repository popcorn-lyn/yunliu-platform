# 智服通最终产品闸门

本文用于在真实平台配置、远程冒烟和截图证据完成后，统一判断项目是否可以交付。

## 1. 运行命令

```bash
cd excel_dify_project
./scripts/final_product_gate.py \
  --evidence ../platform_evidence/evidence.json \
  --remote-smoke ../platform_evidence/reports/remote_smoke.json \
  --gate-output /tmp/zhifutong_final_product_gate.json
```

脚本会按顺序执行：

- `./scripts/check.sh`
- `platform_readiness.py --require-evidence --require-remote-smoke --require-clean`
- `sync_policies.py --sources ../docs/policy_sources.json --output /tmp/zhifutong_policy_sync_final.json`，确认最终知识库来源不是模板占位
- `build_release_package.py --evidence ../platform_evidence/evidence.json --remote-smoke ../platform_evidence/reports/remote_smoke.json`
- `verify_release_package.py --manifest ../docs/release_manifest.json` 根据 `RELEASE_CONTENTS.json` 和仓库白名单核验最终 zip 内文件清单、sha256 和交付元数据一致性
- `final_product_gate.py` 读取 release 包内 `RELEASE_CONTENTS.json`，确认 `git_commit` 与最终自检报告中的 `git.commit` 一致
- `verify_final_artifacts.py` 扫描最终 zip、zip 内文件名、证据 JSON、远程冒烟报告和 readiness 报告中的 token / secret 泄露风险

只有最终产品自检 `overall_status=ready` 时，脚本才会生成 release 包。最终 zip 会附带平台截图证据、证据包内的 `reports/remote_smoke.json` 和归档用的 `platform_evidence/remote_smoke.json`。
如果 `docs/policy_sources.json` 缺失、仍是模板来源或没有启用的真实治理来源，脚本会在生成 release 包前失败。

## 2. 报告口径

闸门报告默认写入：

```text
/tmp/zhifutong_final_product_gate.json
```

关键字段：

- `overall_status=ready`：可以进入最终人工复核和提交。
- `overall_status=failed`：至少一个关键步骤失败，不应提交。
- `release_package`：最终白名单交付包路径。
- `release_package_sha256`：最终白名单交付包 sha256，用于人工复核和后续归档时确认文件未被替换。
- `release_metadata`：从 release 包内 `RELEASE_CONTENTS.json` 提取的安全摘要，包括包名、版本、提交号、文件数、平台证据和远程冒烟报告纳入状态。
- `release_evidence_attachment`：确认本次传入的 `evidence.json` 和 `remote_smoke.json` 已按 sha256 纳入最终 release 包。
- `release_commit_alignment`：确认最终包对应的提交号与最终自检提交号一致。
- `steps[].stdout_tail` / `steps[].stderr_tail`：只保留命令输出尾部，写入报告前会先脱敏常见 token、API key、`api_token=` 查询参数、`X-API-Token` 头和私钥形态。
- `gate_report_verification`：闸门报告写入前的自检步骤，会扫描即将落盘的 JSON；若发现疑似泄漏，会失败并擦除调试输出字段。

## 3. 安全边界

- 真实 token 只通过环境变量或平台 Secret 使用，不写入闸门报告。
- 闸门报告中的命令、stdout 和 stderr 尾部会先做敏感信息脱敏，避免失败日志把 token 或 API key 带入归档 JSON。
- 闸门报告落盘前会再用最终产物扫描规则做一次内存自检，自检不过不会返回 `overall_status=ready`。
- 证据截图必须先脱敏并通过 `validate_platform_evidence.py`。
- `docs/policy_sources.json` 必须填写至少一个真实 HTTPS 政策来源并通过 dry-run 同步计划；只使用 `docs/policy_sources.template.json` 或 `template_only` 状态时，闸门不会生成 release 包。
- 如果远程冒烟报告缺失、失败、只有非最终状态或 `overall_status=ready_with_warnings`，闸门不会生成 release 包。
- 如果远程冒烟报告的 `base_url` 不是绝对 HTTPS 地址，或包含用户名、密码、查询参数、fragment、token，闸门不会生成 release 包。
- 如果远程冒烟报告的 `api_status` 未证明 API token 和签名身份上下文已启用、历史输出已隐藏、输出和审计留存配置有效，未证明审计明细拒绝非审计身份、签名审计员只能读取脱敏明细且敏感发现数为 0，未证明通知或咨询敏感输入会脱敏且响应中无敏感原值，未证明审计汇总拒绝非审计身份且签名审计员只能读取聚合统计，或未证明原始学生明细导出已关闭，闸门不会生成 release 包。
- 如果远程冒烟报告缺少 `frontend_app`、`frontend_assets`、三个插件或任一其他必需检查项，闸门不会生成 release 包。
- 如果远程冒烟报告未证明三个插件无 token 访问会返回 401/403，闸门不会生成 release 包。
- 如果远程冒烟报告未证明 `/files`、`/docs`、`/redoc`、`/openapi.json` 无 token 访问会返回 401/403，闸门不会生成 release 包。
- 如果远程冒烟报告未证明实际生成的 `/download/{filename}` 无 token 访问会返回 401/403，闸门不会生成 release 包。
- 如果远程冒烟报告未证明同一 `/download/{filename}` 带 token 访问会返回 200、非空且有效 xlsx 文件，闸门不会生成 release 包。
- 如果证据包内 `reports/remote_smoke.json` 与 `--remote-smoke` 传入的报告不一致，闸门不会生成 release 包。
- 如果最终 zip 中 `platform_evidence/remote_smoke.json` 与 `platform_evidence/reports/remote_smoke.json` 的元数据或 sha256 不一致，闸门会失败。
- 如果最终 zip 的 `RELEASE_CONTENTS.json` 未证明本次传入的 `evidence.json` 和 `remote_smoke.json` 已纳入，或其中 `evidence.json`、`reports/remote_smoke.json`、`remote_smoke_sha256` 与命令参数文件 sha256 不一致，闸门会失败。
- 如果最终 zip 缺失清单内文件、包含未声明文件、包内文件 sha256 格式错误或与 `RELEASE_CONTENTS.json` 不一致，清单或 zip entry 出现绝对路径、`..` 路径穿越、反斜杠等不安全路径，`package_name`、`package_root`、`version` 或 `generated_at` 不可信，或 `git_commit`、`file_count`、平台证据、远程冒烟元数据自相矛盾，闸门会失败。
- 如果最终包内 `git_commit` 与最终自检报告中的 `git.commit` 不一致，闸门会失败。
- 如果最终 zip 或证据报告中出现真实-looking bearer token、`api_token=<real-value>`、`X-API-Token: <real-value>`、`ZHIFUTONG_API_TOKEN=<real-value>`、`ZHIFUTONG_IDENTITY_CONTEXT_SECRET=<real-value>`、`X-Zhifutong-Identity-Signature: sha256=<hex>`、LLM/Dify/Embedding API key、私钥或常见云/代码平台 key，闸门会失败。
