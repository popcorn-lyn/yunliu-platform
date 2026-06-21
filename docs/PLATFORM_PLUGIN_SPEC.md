# 智服通平台插件规格

本文是大工智能体平台配置插件/API 节点时的接口规格。机器可读 manifest 见 `docs/platform/plugin_manifest.json`，OpenAPI 导入规格见 `docs/platform/openapi.json`；更完整的接口字段见 `docs/API_CONTRACT.md`。

## 1. 使用方式

平台插件统一调用本仓库 FastAPI 服务：

```text
${ZHIFUTONG_API_BASE_URL}
```

平台导入 `docs/platform/openapi.json` 后，必须把 `baseUrl` 替换为证据包中的 `agent.backend_base_url`，也就是平台插件实际调用的 HTTPS 后端地址；不得保留本地 `localhost`、`127.0.0.1` 或占位域名作为最终配置。

公开或团队共享演示时，必须使用平台 Secret 保存 API token：

```http
Authorization: Bearer ${ZHIFUTONG_API_TOKEN}
```

不要把真实 token 写入：

- 平台节点名称
- Prompt
- 文档
- 截图
- 问答日志
- Git 仓库

## 2. 插件清单

如果平台支持通过 OpenAPI 创建插件，可优先导入 `docs/platform/openapi.json`，再按本文核对变量名、分支和安全约束；如果平台只支持手工配置，则以 `docs/platform/plugin_manifest.json` 的字段名为准。

| 插件 | 方法 | 路径 | 作用 |
| --- | --- | --- | --- |
| 就业数据分析插件 | `POST` | `/excel/analyze` | 上传就业 Excel，返回统计摘要、质量提醒、简报初稿和下载链接 |
| 通知生成插件 | `POST` | `/notice/generate` | 根据事项、对象、截止时间和通知类型生成通知初稿 |
| 咨询问答插件 | `POST` | `/consult/ask` | 基于知识库资料回答咨询问题，低置信或未命中时转人工 |

### 2.1 公共失败输出

平台分支不要依赖中文 `message` 做判断，应优先读取 `error_code`：

```json
{
  "status": "error",
  "error_code": "UPLOAD_UNSUPPORTED_FILE_TYPE",
  "message": "文件格式不支持，请上传 .xlsx 或 .xls 文件。"
}
```

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `status` | string | 固定为 `error` |
| `error_code` | string | 稳定错误码，兼容链路可能缺省；定义见 `docs/ERROR_CODES.md` |
| `message` | string | 可展示给用户的安全文案，不包含 traceback、token 或原始学生数据 |

当前 OpenAPI 导入规格已在公共错误响应中声明 `error_code`，枚举值与 `docs/ERROR_CODES.md` 自动校验同步，并覆盖 `400/401/403`；就业数据分析插件额外声明 `413` 文件过大错误。平台配置时建议分支顺序为：先判断 `status == "error"`，再按 `error_code` 路由到文件重传、补字段、鉴权失败、转人工或重新生成文件等处理。

## 3. 就业数据分析插件

### 3.1 请求

```http
POST ${ZHIFUTONG_API_BASE_URL}/excel/analyze
Authorization: Bearer ${ZHIFUTONG_API_TOKEN}
Content-Type: multipart/form-data
```

| 参数 | 类型 | 必填 | 位置 | 说明 |
| --- | --- | --- | --- | --- |
| `excel_file` | file | 是 | form | 平台上传文件节点传入的脱敏就业 Excel |
| `college_scope` | string | 否 | query | 学院经办人授权范围，例如 `计算机学院` |

### 3.2 输出映射

| 后端字段 | 平台变量 | 用途 |
| --- | --- | --- |
| `total_count` | `total_count` | 统计摘要 |
| `implemented_count` | `implemented_count` | 统计摘要 |
| `unimplemented_count` | `unimplemented_count` | 统计摘要 |
| `implementation_rate` | `implementation_rate` | 统计摘要 |
| `data_quality_score` | `data_quality_score` | 质量分支 |
| `warnings` | `quality_warnings` | 质量提醒 |
| `abnormal_data` | `abnormal_data` | 人工复核 |
| `brief_text` | `brief_text` | 简报初稿 |
| `brief_quality_checks` | `brief_quality_checks` | 简报审核 |
| `download_url` | `statistics_download_url` | 统计 Excel 下载 |
| `brief_download_url` | `brief_download_url` | 简报 Word 下载 |
| `llm_brief_prompt` | `llm_brief_prompt` | 已脱敏扫描的润色 Prompt |
| `llm_brief_prompt_redaction` | `brief_prompt_redaction` | Prompt 脱敏结果 |

### 3.3 分支建议

| 条件 | 目标 |
| --- | --- |
| `status != "success"` | API 失败提示 |
| `data_quality_score < 80` | 人工数据复核 |
| `abnormal_data.length > 0` | 人工数据复核 |
| `brief_quality_checks` 存在 `status != "pass"` | 简报人工审核 |

### 3.4 LLM 边界

- LLM 节点只能消费统计摘要、质量提醒、简报初稿和已脱敏 Prompt。
- 不传递原始 Excel 行。
- 不让 LLM 重新计算就业率、排名或人数。
- 不让 LLM 编造同比、原因、会议、领导活动或附件。

## 4. 通知生成插件

### 4.1 请求

```http
POST ${ZHIFUTONG_API_BASE_URL}/notice/generate
Authorization: Bearer ${ZHIFUTONG_API_TOKEN}
Content-Type: application/json
```

```json
{
  "topic": "请各学院核查2026届毕业生就业进展数据",
  "audience": "各学部、学院",
  "deadline": "2026年6月20日17:00前",
  "notice_type": "核查通知"
}
```

| 参数 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `topic` | string | 否 | 通知事项 |
| `audience` | string | 否 | 通知对象 |
| `deadline` | string | 否 | 截止时间，缺失时必须人工确认 |
| `notice_type` | string | 否 | `催报通知`、`会议通知`、`核查通知`、`情况通报`、`工作总结` |

### 4.2 输出映射

| 后端字段 | 平台变量 | 用途 |
| --- | --- | --- |
| `notice_text` | `notice_text` | 通知初稿 |
| `notice_type` | `notice_type_resolved` | 实际通知类型 |
| `notice_template` | `notice_template` | 模板信息 |
| `notice_metadata` | `notice_metadata` | 事项、对象、截止时间 |
| `notice_redaction` | `notice_redaction` | 通知正文和元数据脱敏摘要 |
| `publication_approval` | `notice_publication_approval` | 发布审批状态和阻断/复核原因 |
| `llm_prompt` | `notice_llm_prompt` | 已脱敏扫描的润色 Prompt |
| `llm_prompt_redaction` | `notice_prompt_redaction` | Prompt 脱敏结果 |

### 4.3 分支建议

| 条件 | 目标 |
| --- | --- |
| `notice_template.fallback == true` | 人工材料审核 |
| `notice_metadata.deadline` 为空 | 人工材料审核 |
| `publication_approval.publish_allowed == false` | 人工材料审核，不得正式发布 |
| `notice_prompt_redaction.contains_sensitive_data == true` | 展示已脱敏提示 |

### 4.4 LLM 边界

- 不改变事项、对象、截止时间和通知类型。
- 不新增联系人、电话、地点、附件、会议室或政策依据。
- 不复述敏感原值。

## 5. 咨询问答插件

### 5.1 请求

```http
POST ${ZHIFUTONG_API_BASE_URL}/consult/ask
Authorization: Bearer ${ZHIFUTONG_API_TOKEN}
Content-Type: application/json
```

```json
{
  "question": "学生网签后还需要纸质三方吗？"
}
```

### 5.2 输出映射

| 后端字段 | 平台变量 | 用途 |
| --- | --- | --- |
| `answer` | `consult_answer` | 确定性答复 |
| `answer_llm` | `consult_answer_llm` | 可选 LLM 答复 |
| `retrieval_status` | `retrieval_status` | 检索状态 |
| `sources_detail` | `sources_detail` | 来源片段 |
| `citations` | `citations` | 引用 |
| `handoff_required` | `handoff_required` | 是否转人工 |
| `redaction` | `redaction` | 脱敏结果 |
| `llm_prompt` | `consult_llm_prompt` | 已脱敏扫描的 LLM Prompt |

### 5.3 分支建议

| 条件 | 目标 |
| --- | --- |
| `retrieval_status != "hit"` | 转人工 |
| `handoff_required == true` | 转人工 |
| `citations.length == 0` | 不作为确定性政策答复 |
| `redaction.contains_sensitive_data == true` | 提示已脱敏，不复述原值 |

### 5.4 LLM 边界

- 只能依据 `consult_answer`、`sources_detail`、`citations` 和 `consult_llm_prompt` 回答。
- 资料未命中时不编造政策。
- 不展示或还原手机号、学号、身份证号、邮箱等敏感原值。

## 6. 平台发布前检查

- [ ] 三个插件都使用平台 Secret 保存 `ZHIFUTONG_API_TOKEN`。
- [ ] 如使用 OpenAPI 导入，导入文件为 `docs/platform/openapi.json`，导入后字段与 `docs/platform/plugin_manifest.json` 一致。
- [ ] LLM 节点没有消费原始 Excel 明细。
- [ ] 低置信、敏感信息、质量风险都有人工复核或转人工分支。
- [ ] 推荐问题能覆盖三个主要工作流。
- [ ] 运行 `excel_dify_project/scripts/validate_platform_contract.py`，确认 manifest、OpenAPI、真实 FastAPI 路由和脱敏样例响应一致。
- [ ] 运行 `tests/test_platform_plugin_contract.py`，确认 manifest 输出字段与真实 API 响应一致。
- [ ] 参赛期间模块权限只开放给本团队成员。
- [ ] 用脱敏样例跑通过一次平台端到端演示。
