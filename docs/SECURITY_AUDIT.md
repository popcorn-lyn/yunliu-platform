# 智服通审计日志基线

本文档记录阶段 6 审计日志的安全基线、当前实现和后续验收建议。当前代码已接入基础 JSONL 审计日志、审计查询接口、审计摘要报表、审计日志留存清理、演示级 RBAC 和签名身份上下文；后续仍需接入学校统一身份源、正式角色生命周期和更细粒度资源授权。所有实现必须优先遵守 `docs/SECURITY_BASELINE.md` 的数据最小化和 LLM 安全要求。

## 1. 目标与边界

审计日志用于追踪敏感操作、异常访问和安全拦截，支持事后排查、演示验收和最小化合规留痕。审计日志不是业务数据备份，不得成为新的敏感数据存储。

必须记录：

- 事件类型。
- 事件时间。
- 请求路径和 HTTP 方法。
- 响应状态或业务状态。
- `request_id`，并通过 `X-Request-ID` 响应头返回。
- 角色或认证状态；没有登录态时记录 `anonymous` 或 `token_missing` 等枚举。
- 文件名安全摘要，例如哈希摘要、公开输出文件名或不含个人信息的规范化 basename。
- 错误码和用户可见公开错误信息。
- 脱敏动作和敏感类型枚举，例如 `phone`、`id_card`、`student_id`、`email`。

禁止记录：

- 原始 Excel 明细行、单元格内容或 Sheet 全量内容。
- 咨询问题全文、Prompt 全文或外部 LLM 请求正文。
- 手机号、身份证号、学号、邮箱、姓名、家庭住址等可识别个人信息。
- 用户上传文件原名中疑似含个人敏感信息的部分。
- Python traceback、环境变量、密钥、token 或 Cookie。

## 2. 当前 JSONL 字段

当前实现使用结构化 JSON Lines，每行一条事件，字段保持稳定：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `event` | string | 稳定事件类型，见第 3 节 |
| `timestamp` | string | ISO 8601 时间 |
| `request_id` | string | 请求级追踪 ID |
| `actor` | string | `system`、`local_demo`、`authenticated`、`anonymous` 或 `token_invalid_or_missing` |
| `role` | string | `admin`、`employment_admin`、`college_operator`、`consult_admin`、`auditor`、`system` 或 `unknown` |
| `method` | string | HTTP 方法；后台清理任务可为空或为 `SYSTEM` |
| `path` | string | 请求路径，不含 query 中的敏感参数 |
| `status_code` | number | HTTP 状态码；后台任务可记录 `0` |
| `metadata.file.name_hash` | string | 文件名安全摘要，短哈希，不记录原名 |
| `metadata.file.suffix` | string | `.xlsx`、`.xls`、`.docx` 等非敏感扩展名 |
| `metadata.redaction.redacted_fields` | array | 只记录敏感类型枚举，不记录原文 |
| `metadata` | object | 只允许非敏感计数、阈值、清理数量、业务状态等 |

字段约束：

- `path` 应先去除 token、文件临时路径、查询正文等敏感参数。
- `metadata.file.name_hash` 使用不可逆短摘要；不要把上传原名直接写入审计日志。
- 公开错误说明必须来自错误码表或安全文案，不拼接异常详情。
- `metadata` 可记录 `row_count`、`output_count`、`ttl_hours`、`redaction_action` 等非敏感信息。

## 3. 事件类型

| 当前事件 | 触发场景 | 必填补充字段 | 敏感性要求 |
| --- | --- | --- | --- |
| `excel.analyze.success` | Excel 上传并完成分析 | `metadata.file`、`output_file`、`brief_file`、`original_rows`、`included_rows` | 不记录原始文件名、明细行或单元格值 |
| `excel.analyze.error` | 上传缺文件、类型错误、过大、读取失败、质量阻断 | `error_type`、`message` | 不记录失败文件内容或 Pandas traceback |
| `download.success` | 输出文件下载成功 | `metadata.file`、`size_bytes` | 不记录本地绝对路径 |
| `download.denied` | 下载越界、历史文件拒绝或类型拒绝 | `metadata.file`、`message` | 不回显请求中的可疑路径 |
| `download.not_found` | 下载文件不存在或已清理 | `metadata.file` | 不记录本地绝对路径 |
| `files.list` | 访问 `/files` | `count`、`scope` | 只记录返回数量，不记录完整文件清单 |
| `auth.failed` | token 缺失、无效或签名身份上下文校验失败 | `status_code`、安全原因枚举 | 不记录 token、Cookie、Authorization 头或签名密钥 |
| `consult.ask` | 咨询知识库命中、未命中或脱敏 | `status`、`retrieval_status`、`handoff_required`、`redaction`、`source_count` | 不记录咨询问题全文，只记录命中状态和敏感类型 |
| `consult.empty_question` | 咨询问题为空 | `status_code` | 不记录请求正文 |
| `notice.generate` | 生成通知初稿和发布审批状态 | `notice_type`、`template_id`、`publication_status`、`publish_allowed`、`notice_redaction` | 不记录未脱敏的通知事项、对象、截止时间或正文 |
| `notice.review` | 通知正式发布前复核 | `publication_status`、`publish_allowed`、`check_count` | 不记录通知正文原文 |
| `brief.review` | 简报数字、附件和发布审批复核 | `checked`、`failed`、`needs_revision`、`publication_status`、`publish_allowed` | 不记录简报全文 |
| `sample_data.download` | 样例数据下载 | `metadata.file` | 样例也按下载事件留痕 |
| `sample_data.download_missing` | 样例数据缺失 | `status_code` | 不记录本地绝对路径 |
| `outputs.cleanup` | 启动或定时清理过期输出 | `removed_count` | 不记录被清理文件的完整路径或原始敏感文件名 |
| `audit.cleanup` | 启动时清理过期审计 JSONL 行 | `removed_count`、`retention_days` | 不记录被清理行的正文 |
| `audit.events.list` | 审计员或管理员查询审计日志 | `event_filter`、`limit`、`returned_count` | 查询响应和查询事件均不得包含敏感原文 |
| `audit.summary.view` | 审计员或管理员查看审计摘要报表 | `window_days`、`total_events` | 摘要只返回聚合计数，不返回审计 metadata 原文 |
| `rbac.denied` | 角色不足，拒绝访问高风险接口 | `required_roles`、`role`、`resource` | 不记录 token 或用户输入正文 |

后续如新增简报生成、通知生成、后台任务或更多管理接口，应沿用同一命名规则：动词结果清晰、字段稳定、默认不含敏感原文。

## 4. RBAC 与审计建议

阶段 6 已接入演示级 RBAC、学院行级分析授权、文件级资源范围授权雏形和签名身份上下文。当前角色来源优先级为：通过 `ZHIFUTONG_IDENTITY_CONTEXT_SECRET` 验签通过的 `X-Zhifutong-Identity`，其次是可信配置 `ZHIFUTONG_DEFAULT_ROLE` 或本地演示/可信网关注入的 `X-Zhifutong-Role`；文件范围优先来自签名身份上下文中的 `resource_scope`，其次才是可信代理场景下的 `X-Zhifutong-Resource-Scope`。公开部署时必须配置 `ZHIFUTONG_API_TOKEN`，平台或可信网关应使用签名身份上下文注入角色、学院范围和资源范围，不能直接信任公网用户自填 header。平台身份接入契约见 `docs/PLATFORM_IDENTITY_GATEWAY.md` 和 `docs/platform/identity_gateway_contract.json`，并由 `scripts/validate_identity_gateway_contract.py` 校验。

- `admin`：系统配置、角色管理和高风险操作。
- `employment_admin`：上传就业 Excel、下载统计输出、处理历史输出。
- `college_operator`：仅分析授权学院行，查看与资源范围匹配的当前会话文件，下载授权输出。
- `consult_admin`：维护咨询知识库和查看咨询命中质量。
- `auditor`：只读查看审计日志和安全报表。

当前 `/excel/analyze` 允许 `admin` 和 `employment_admin` 全量分析；`college_operator` 必须提供学院范围，且只统计授权学院行；`/files` 与 `/download/{filename}` 对 `college_operator` 执行资源范围匹配；`/audit/events` 和 `/audit/summary` 仅允许 `admin` 和 `auditor`。权限拒绝时必须写入 `auth.failed` 或 `rbac.denied`，错误码优先使用 `AUTH_REQUIRED`、`AUTH_FORBIDDEN`、`AUDIT_LOG_QUERY_FORBIDDEN`、`RBAC_ROLE_REQUIRED` 或 `RBAC_SCOPE_DENIED`。

签名身份上下文格式：

- `X-Zhifutong-Identity`：base64url 编码 JSON，包含 `role`、`exp`，可选 `sub`、`college_scope` 和 `resource_scope`。
- `X-Zhifutong-Identity-Signature`：对上一个 header 原文使用 `ZHIFUTONG_IDENTITY_CONTEXT_SECRET` 做 HMAC-SHA256，格式为 `sha256=<hex>`。
- `exp` 必须在未来，最长不超过 24 小时；签名错误、过期、角色非法或缺少服务端密钥都会返回 401 并写入 `auth.failed`，审计日志只记录原因枚举。

## 5. 验收清单

- [x] 配置 `ZHIFUTONG_API_TOKEN` 后，无 token 访问受保护接口会产生 `auth.failed` 审计事件。
- [x] `X-Zhifutong-Identity` 可在未开启 `ZHIFUTONG_TRUST_PROXY_HEADERS` 的情况下提供已签名角色、学院范围和资源范围；篡改或过期会产生 `auth.failed`，不会回退为默认角色。
- [x] 上传成功产生 `excel.analyze.success`，上传失败产生 `excel.analyze.error`。
- [x] 下载成功产生 `download.success`，下载拒绝产生 `download.denied`，文件缺失产生 `download.not_found`。
- [x] 访问文件列表产生 `files.list`，只记录返回数量和请求状态。
- [x] 咨询命中、未命中和脱敏统一产生 `consult.ask`，只记录检索状态、转人工状态、来源数量和脱敏类型。
- [x] 样例数据下载产生 `sample_data.download`。
- [x] 服务启动清理过期输出产生 `outputs.cleanup`，只记录清理数量。
- [x] 审计日志中搜索手机号、身份证号、学号、邮箱、咨询问题全文和 Excel 明细样例，均应无命中。
- [x] 审计日志中不出现 `Authorization`、`Cookie`、`.env`、traceback 或本地绝对敏感路径。
- [x] 每条请求审计记录都有 `request_id`。
- [x] 审计日志文件不进入 Git，默认受 `.gitignore` 和部署平台日志策略保护。
- [x] `college_operator` 无法生成全量就业分析；提供学院范围时只统计授权学院行，拒绝时写入 `rbac.denied`。
- [x] `college_operator` 只能列出和下载匹配 `X-Zhifutong-Resource-Scope` 的当前会话文件，跨 scope 下载拒绝时写入 `rbac.denied`。
- [x] `/audit/events` 只允许 `admin` 和 `auditor` 查询，支持 `event` 过滤和 `limit` 限制。
- [x] `/audit/summary` 只允许 `admin` 和 `auditor` 查询，支持 `window_days` 窗口并返回事件、状态、actor、role、path 和拒绝类事件的聚合计数。
- [x] `scripts/export_audit_report.py` 可导出脱敏 Markdown/JSON 周期审计报表，并对拒绝类事件、5xx 和异常日志行生成告警。
- [x] 非审计角色访问 `/audit/events` 返回 403，并写入 `rbac.denied`。
- [x] 审计查询响应会再次脱敏，不返回 token、Cookie、原始学生明细、咨询问题全文、上传原始文件名或本地绝对敏感路径。
- [x] 审计日志按 `ZHIFUTONG_AUDIT_RETENTION_DAYS=30` 默认留存，启动时清理过期 JSONL 行。
- [x] 输出文件资源范围登记已持久化到本地 registry，服务重启后仍可按 `X-Zhifutong-Resource-Scope` 恢复文件级授权，并会自动裁剪已不存在输出文件的授权记录。
- [ ] 学校统一身份源、正式角色生命周期、批次/审计范围等更完整的持久化资源授权策略仍待接入；当前已提供签名身份上下文契约和校验脚本，供平台或可信网关落地。

## 6. 手工验证建议

实现代码后，可用以下思路验收：

1. 使用脱敏样例上传一次合法 Excel，确认产生 `excel.analyze.success`。
2. 上传空文件、超大文件和非 Excel 文件，确认产生 `excel.analyze.error` 且错误说明稳定。
3. 不带 token 访问受保护接口，确认产生 `auth.failed` 且日志不含 token 原文。
4. 下载接口返回的公开输出文件，确认产生 `download.success`。
5. 尝试路径穿越或历史输出下载，确认产生 `download.denied`。
6. 发起含手机号、身份证号、学号、邮箱的咨询问题，确认 Prompt 被脱敏或阻断，审计日志只记录敏感类型。
7. 启动服务触发过期输出清理，确认产生 `outputs.cleanup`。
8. 用 `employment_admin` 访问 `/audit/events`，确认返回 403 并产生 `rbac.denied`。
9. 用 `auditor` 或 `admin` 访问 `/audit/events?event=files.list&limit=50`，确认只返回脱敏事件。
10. 用 `auditor` 或 `admin` 访问 `/audit/summary?window_days=7`，确认只返回聚合计数并产生 `audit.summary.view`。
11. 构造超过 `ZHIFUTONG_AUDIT_RETENTION_DAYS` 的旧审计行，确认启动清理后产生 `audit.cleanup`。
12. 对审计日志执行敏感值扫描，确认没有原始 Excel 明细、咨询问题全文或个人标识。
13. 使用 `scripts/sign_identity_context.py --role auditor --ttl-minutes 5` 生成签名 header，确认 `/audit/events` 可访问；篡改签名后应返回 401 并写入 `auth.failed`。
