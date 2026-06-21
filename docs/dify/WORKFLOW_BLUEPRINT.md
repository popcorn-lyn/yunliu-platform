# 阶段 5 Dify 多智能体工作流蓝图

本文档给出阶段 5 可复现的 Dify Workflow 骨架。它不是 Dify 官方导出 DSL，而是面向配置人员和后续 DSL 转换脚本的流程说明；结构化草案见 [`workflow_blueprint.json`](/Users/lianghao/Work/学生服务中心智能体/yunliu-platform/docs/dify/workflow_blueprint.json)，字段映射见 [`API_VARIABLES.md`](/Users/lianghao/Work/学生服务中心智能体/yunliu-platform/docs/dify/API_VARIABLES.md)。

## 1. 目标和边界

阶段 5 覆盖三个应用或子流程：

| 应用 | 子流程 ID | 目标 | 自动化边界 |
| --- | --- | --- | --- |
| 就业数据分析智能体 | `employment_data_analysis_agent` | 上传合成或脱敏后的就业统计表，生成统计摘要、质量提醒、简报草稿和下载链接 | 后端负责统计、异常检测和简报确定性初稿；LLM 只做受控撰写和审核 |
| 学生咨询问答助手 | `student_consultation_qa_assistant` | 基于知识库命中内容回答政策或流程咨询 | 未命中、部分命中、敏感信息阻断时转人工；LLM 不能补政策 |
| 材料生成助手 | `material_generation_assistant` | 生成核查通知、催报通知、会议通知等材料初稿 | 后端生成确定性通知；LLM 只润色，不新增联系人、地点、附件 |

全流程不得包含真实学生数据。示例变量仅使用占位符或合成字段，例如 `SYNTHETIC_2026_EMPLOYMENT.xlsx`、`示例学院A`、`2026年6月20日17:00前`。

## 2. 全局变量

| 变量 | 类型 | 示例 | 说明 |
| --- | --- | --- | --- |
| `api_base_url` | string | `https://your-demo-domain.example` | 平台插件实际调用的 HTTPS 后端地址；平台配置时替换为证据包中的 `agent.backend_base_url` |
| `api_token` | secret | `${ZHIFUTONG_API_TOKEN}` | 可选 API Token；公开部署必须配置 |
| `workflow_run_id` | string | `wf_phase5_placeholder` | Dify 运行 ID 或外部追踪 ID |
| `selected_app` | enum | `employment_data_analysis_agent` | 入口路由：就业分析、咨询问答、材料生成 |
| `excel_file` | file | `SYNTHETIC_2026_EMPLOYMENT.xlsx` | 就业分析输入文件，只允许合成或已脱敏文件 |
| `student_question` | string | `网签后还需要纸质三方吗？` | 咨询输入，不应包含姓名、学号、手机号等敏感明细 |
| `notice_topic` | string | `请各学院核查2026届毕业生就业进展数据` | 材料生成事项 |
| `notice_audience` | string | `各学部、学院` | 材料生成对象 |
| `notice_deadline` | string | `2026年6月20日17:00前` | 材料生成截止时间 |
| `notice_type` | enum | `核查通知` | `催报通知`、`会议通知`、`核查通知`、`情况通报`、`工作总结` |

## 3. 节点顺序总览

1. `start_phase5`：接收入口变量和上传文件。
2. `guard_input_preflight`：检查路由、必填输入和敏感信息风险。
3. `route_by_selected_app`：按 `selected_app` 分流。
4. 就业数据分析子流程：
   - `http_excel_analyze`
   - `cond_excel_api_status`
   - `cond_employment_quality_gate`
   - `human_employment_data_review`
   - `llm_brief_writer_agent`
   - `llm_brief_review_agent`
   - `cond_brief_review_gate`
   - `llm_brief_revision_agent`
   - `human_employment_publish_review`
   - `end_employment_result`
5. 学生咨询问答子流程：
   - `http_consult_ask`
   - `cond_consult_api_status`
   - `cond_consult_security_gate`
   - `cond_consult_retrieval_gate`
   - `llm_consult_answer_polisher`
   - `human_consult_handoff`
   - `end_consult_result`
6. 材料生成子流程：
   - `http_notice_generate`
   - `cond_notice_api_status`
   - `cond_notice_metadata_gate`
   - `llm_notice_polisher`
   - `llm_material_review_agent`
   - `cond_material_review_gate`
   - `human_material_publish_review`
   - `end_material_result`
7. 公共失败分支：
   - `fail_api_unavailable`
   - `fail_security_blocked`
   - `fail_invalid_input`

## 4. HTTP 节点配置

### 4.1 `http_excel_analyze`

| 配置项 | 值 |
| --- | --- |
| Method | `POST` |
| URL | `${api_base_url}/excel/analyze` |
| Headers | `Authorization: Bearer ${api_token}`；`X-Zhifutong-Role: employment_admin`；本地免鉴权时可留空 |
| Body | `multipart/form-data` |
| File 字段 | `excel_file=${excel_file}` |
| Timeout | 120 秒 |
| Retry | 1 次；仅对网络超时或 5xx 重试 |
| 成功条件 | HTTP 2xx 且 `status == "success"` |

输出映射：

| API 字段 | Dify 变量 |
| --- | --- |
| `status` | `excel_status` |
| `message` | `excel_message` |
| `original_filename` | `original_filename` |
| `original_rows` | `original_rows` |
| `included_rows` | `included_rows` |
| `total_count` | `total_count` |
| `implemented_count` | `implemented_count` |
| `unimplemented_count` | `unimplemented_count` |
| `implementation_rate` | `implementation_rate` |
| `degree_summary` | `degree_summary` |
| `top_unimplemented` | `top_unimplemented` |
| `data_quality_score` | `data_quality_score` |
| `warnings` | `quality_warnings` |
| `abnormal_data` | `abnormal_data` |
| `quality_report_summary` | `quality_report_summary` |
| `chart_data` | `chart_data` |
| `brief_text` | `brief_text` |
| `brief_sections` | `brief_sections` |
| `brief_quality_checks` | `brief_quality_checks` |
| `brief_data_sources` | `brief_data_sources` |
| `llm_brief_prompt` | `llm_brief_prompt` |
| `llm_brief_prompt_redaction` | `brief_prompt_redaction` |
| `download_url` | `statistics_download_url` |
| `brief_download_url` | `brief_download_url` |
| `raw_detail_exported` | `raw_detail_exported` |

失败分支：

| 条件 | 目标节点 |
| --- | --- |
| HTTP 非 2xx、超时或 JSON 解析失败 | `fail_api_unavailable` |
| `excel_status != "success"` | `fail_invalid_input` |
| `raw_detail_exported == true` | `human_employment_data_review` |
| `data_quality_score < 80` | `human_employment_data_review` |
| `abnormal_data` 非空 | `human_employment_data_review` |
| `brief_quality_checks` 存在未通过项 | `human_employment_data_review` |

### 4.2 `http_consult_ask`

| 配置项 | 值 |
| --- | --- |
| Method | `POST` |
| URL | `${api_base_url}/consult/ask` |
| Headers | `Authorization: Bearer ${api_token}`、`Content-Type: application/json` |
| Body | `{"question":"${student_question}"}` |
| Timeout | 30 秒 |
| Retry | 1 次；仅对网络超时或 5xx 重试 |
| 成功条件 | HTTP 2xx 且 `consult_status` 不为 `error` |

输出映射：

| API 字段 | Dify 变量 |
| --- | --- |
| `status` | `consult_status` |
| `retrieval_status` | `retrieval_status` |
| `answer` | `consult_answer` |
| `sources` | `consult_sources` |
| `sources_detail` | `sources_detail` |
| `citations` | `citations` |
| `handoff_required` | `handoff_required` |
| `redaction.contains_sensitive_data` | `contains_sensitive_data` |
| `redaction.action` | `redaction_action` |
| `redaction.redacted_fields` | `redacted_fields` |
| `llm_prompt` | `consult_llm_prompt` |

失败分支：

| 条件 | 目标节点 |
| --- | --- |
| HTTP 非 2xx、超时或 JSON 解析失败 | `fail_api_unavailable` |
| `consult_status == "error"` | `fail_invalid_input` |
| `redaction_action == "blocked"` | `fail_security_blocked` |
| `retrieval_status == "blocked"` | `fail_security_blocked` |
| `retrieval_status in ["not_found", "partial"]` | `human_consult_handoff` |
| `handoff_required == true` | `human_consult_handoff` |
| `citations` 为空 | `human_consult_handoff` |

### 4.3 `http_notice_generate`

| 配置项 | 值 |
| --- | --- |
| Method | `POST` |
| URL | `${api_base_url}/notice/generate` |
| Headers | `Authorization: Bearer ${api_token}`、`Content-Type: application/json` |
| Body | `{"topic":"${notice_topic}","audience":"${notice_audience}","deadline":"${notice_deadline}","notice_type":"${notice_type}"}` |
| Timeout | 30 秒 |
| Retry | 1 次；仅对网络超时或 5xx 重试 |
| 成功条件 | HTTP 2xx 且 `notice_status == "success"` |

输出映射：

| API 字段 | Dify 变量 |
| --- | --- |
| `status` | `notice_status` |
| `notice_type` | `notice_type_resolved` |
| `notice_template.id` | `notice_template_id` |
| `notice_template.name` | `notice_template_name` |
| `notice_template.fallback` | `notice_template_fallback` |
| `notice_metadata.topic` | `notice_topic_resolved` |
| `notice_metadata.audience` | `notice_audience_resolved` |
| `notice_metadata.deadline` | `notice_deadline_resolved` |
| `notice_metadata.generated_at` | `notice_generated_at` |
| `notice_text` | `notice_text` |
| `notice_redaction` | `notice_redaction` |
| `publication_approval` | `notice_publication_approval` |
| `llm_prompt` | `notice_llm_prompt` |
| `llm_prompt_redaction` | `notice_prompt_redaction` |

失败分支：

| 条件 | 目标节点 |
| --- | --- |
| HTTP 非 2xx、超时或 JSON 解析失败 | `fail_api_unavailable` |
| `notice_status != "success"` | `fail_invalid_input` |
| `notice_template_fallback == true` | `human_material_publish_review` |
| `notice_deadline_resolved` 为空或为默认兜底值 | `human_material_publish_review` |
| `notice_topic_resolved`、`notice_audience_resolved` 任一为空 | `human_material_publish_review` |
| `publication_approval.publish_allowed == false` | `human_material_publish_review` |

## 5. LLM 节点输入输出

### 5.1 `llm_brief_writer_agent`

角色：简报撰写智能体。它是“生成 + 审核”双智能体闭环中的生成方。

输入变量：

| 变量 | 用途 |
| --- | --- |
| `llm_brief_prompt` | 后端生成并已脱敏扫描的受控提示词 |
| `brief_prompt_redaction` | 简报 Prompt 脱敏结果 |
| `brief_text` | 确定性简报初稿 |
| `brief_sections` | 结构化段落 |
| `brief_data_sources` | 数据来源 |
| `total_count`、`implemented_count`、`unimplemented_count`、`implementation_rate` | 必须逐字保留的核心统计数字 |
| `degree_summary`、`top_unimplemented` | 可引用的汇总表 |
| `quality_warnings`、`abnormal_data`、`brief_quality_checks` | 风险提示 |

系统提示约束：

```text
你是高校就业工作简报撰写智能体。只能基于输入字段撰写或润色材料。
必须保留 total_count、implemented_count、unimplemented_count、implementation_rate 等核心数字，不得重新计算、四舍五入或改写。
不得新增同比、环比、历史趋势、政策变化、领导活动、学院访谈、联系人、电话、地点、附件名或原因解释。
不得输出姓名、学号、身份证号、手机号、邮箱、家庭住址等个人敏感信息。
如果质量检查、异常检测或数据质量分提示需要复核，必须在 output.risk_notes 中说明“建议人工复核后发布”。
```

输出 JSON：

```json
{
  "draft_title": "2026届毕业生就业进展简报（合成示例）",
  "draft_body": "受控简报正文",
  "used_numbers": {
    "total_count": "{{total_count}}",
    "implemented_count": "{{implemented_count}}",
    "unimplemented_count": "{{unimplemented_count}}",
    "implementation_rate": "{{implementation_rate}}"
  },
  "risk_notes": ["如存在质量提醒，列出人工复核提示"],
  "source_refs": ["brief_data_sources 中的来源标识"]
}
```

### 5.2 `llm_brief_review_agent`

角色：审核校验智能体。它是双智能体闭环中的审核方。

输入变量：

| 变量 | 用途 |
| --- | --- |
| `llm_brief_writer_agent.draft_body` | 待审核简报 |
| `total_count`、`implemented_count`、`unimplemented_count`、`implementation_rate` | 数字一致性基准 |
| `degree_summary`、`top_unimplemented` | 可允许出现的数字来源 |
| `brief_quality_checks` | 后端确定性检查 |
| `brief_data_sources` | 来源边界 |
| `sensitive_patterns` | 敏感信息类型清单，不含真实值 |

审核检查：

| 检查项 | 失败条件 |
| --- | --- |
| 数字一致性 | 核心数字缺失、改写、重新计算或与输入不一致 |
| 敏感信息 | 出现姓名、学号、身份证号、手机号、邮箱、住址等明细 |
| 虚构内容 | 出现输入中没有的政策、同比、原因解释、联系人、电话、地点、附件 |
| 质量门禁 | `brief_quality_checks` 存在未通过项但正文未提示人工复核 |

系统提示约束：只能基于输入字段审核；不得引入或通过输入中没有的事实、政策、联系人、电话、地点、附件、原因解释或趋势；不得输出学生直接标识。

输出 JSON：

```json
{
  "review_status": "pass",
  "score": 95,
  "number_consistency": "pass",
  "sensitive_info": "pass",
  "hallucination_check": "pass",
  "required_fixes": [],
  "human_review_required": false
}
```

闭环规则：

| 条件 | 动作 |
| --- | --- |
| `review_status == "pass"` 且 `human_review_required == false` | 进入 `human_employment_publish_review` 做发布前人工确认 |
| `review_status == "revise"` 且 `revision_count < 1` | 进入 `llm_brief_revision_agent`，只按 `required_fixes` 修订一次 |
| `review_status == "fail"` 或修订后仍未通过 | 进入 `human_employment_publish_review`，标记“不得自动发布” |

### 5.3 `llm_brief_revision_agent`

角色：简报修订智能体。只允许根据审核意见做一次局部修订。

输入变量：`draft_body`、`required_fixes`、核心统计字段、`brief_data_sources`。

输出 JSON：

```json
{
  "revised_body": "修订后的简报正文",
  "applied_fixes": ["逐条对应 required_fixes"],
  "revision_count": 1
}
```

安全限制：只能基于待修订稿、审核意见、核心统计数字和来源引用做局部修订；不得引入新的事实、数字、来源、联系人、电话、地点、附件名或学生直接标识。

### 5.4 `llm_consult_answer_polisher`

角色：咨询答复润色智能体。

输入变量：`consult_answer`、`sources_detail`、`citations`、`consult_llm_prompt`、`retrieval_status`、`handoff_required`、`contains_sensitive_data`、`redacted_fields`。

输出 JSON：

```json
{
  "answer": "依据知识库命中内容润色后的答复",
  "citations": ["引用文件或章节"],
  "handoff_required": false,
  "safety_note": "如发生脱敏，仅说明已脱敏处理"
}
```

约束：

| 条件 | 处理 |
| --- | --- |
| `retrieval_status != "hit"` | 不调用本节点，转 `human_consult_handoff` |
| `handoff_required == true` | 不调用本节点，转 `human_consult_handoff` |
| `contains_sensitive_data == true` | 不复述敏感值，仅提示已脱敏 |
| `citations` 为空 | 不调用本节点，转 `human_consult_handoff` |

### 5.5 `llm_notice_polisher`

角色：通知材料润色智能体。

输入变量：`notice_text`、`notice_llm_prompt`、`notice_prompt_redaction`、`notice_topic_resolved`、`notice_audience_resolved`、`notice_deadline_resolved`、`notice_type_resolved`、`notice_template_name`。

输出 JSON：

```json
{
  "notice_title": "通知标题",
  "notice_body": "正式通知正文",
  "preserved_metadata": {
    "topic": "{{notice_topic_resolved}}",
    "audience": "{{notice_audience_resolved}}",
    "deadline": "{{notice_deadline_resolved}}"
  },
  "risk_notes": []
}
```

约束：只能基于确定性通知初稿、提示词、脱敏摘要和元数据润色；不得改变事项、对象、截止时间；不得新增联系人、电话、地点、附件、政策依据或会议室。

### 5.6 `llm_material_review_agent`

角色：材料审核智能体。

输入变量：`llm_notice_polisher.notice_body`、`notice_topic_resolved`、`notice_audience_resolved`、`notice_deadline_resolved`、`notice_template_fallback`。

输出 JSON：

```json
{
  "review_status": "pass",
  "metadata_consistency": "pass",
  "unsupported_content": [],
  "sensitive_info": "pass",
  "human_review_required": false
}
```

系统提示约束：只能基于通知正文、元数据、模板兜底标记和敏感类型清单审核；不得通过未提供的电话、地点、联系人、附件、政策依据、会议室或学生明细。

失败条件：正文改变事项、对象、截止时间，或新增未提供的电话、地点、联系人、附件、政策依据、学生明细。

## 6. 条件分支

### 6.1 输入预检

| 条件 | 分支 |
| --- | --- |
| `selected_app` 不在三个应用 ID 中 | `fail_invalid_input` |
| 就业分析缺少 `excel_file` | `fail_invalid_input` |
| 咨询问答缺少 `student_question` | `fail_invalid_input` |
| 材料生成缺少 `notice_topic` 或 `notice_audience` | `fail_invalid_input` |
| 任意用户输入疑似包含身份证号、手机号、邮箱、详细住址 | `fail_security_blocked` 或要求用户改用脱敏描述 |

### 6.2 就业分析质量门禁

| 条件 | 分支 |
| --- | --- |
| `data_quality_score >= 80` 且 `abnormal_data` 为空且 `brief_quality_checks` 全部通过 | `llm_brief_writer_agent` |
| `data_quality_score < 80` | `human_employment_data_review` |
| `abnormal_data` 非空 | `human_employment_data_review` |
| `brief_quality_checks` 有未通过项 | `human_employment_data_review` |

### 6.3 简报审核门禁

| 条件 | 分支 |
| --- | --- |
| `review_status == "pass"` | `human_employment_publish_review` |
| `review_status == "revise"` 且 `revision_count < 1` | `llm_brief_revision_agent` |
| `review_status in ["fail", "blocked"]` | `human_employment_publish_review` |
| 修订后仍未通过 | `human_employment_publish_review` |

### 6.4 咨询问答门禁

| 条件 | 分支 |
| --- | --- |
| `redaction_action == "blocked"` | `fail_security_blocked` |
| `retrieval_status == "hit"` 且 `citations` 非空且 `handoff_required == false` | `llm_consult_answer_polisher` |
| `retrieval_status in ["partial", "not_found"]` | `human_consult_handoff` |
| `handoff_required == true` | `human_consult_handoff` |

### 6.5 材料生成门禁

| 条件 | 分支 |
| --- | --- |
| `notice_status == "success"` 且元数据完整 | `llm_notice_polisher` |
| `notice_template_fallback == true` | `human_material_publish_review` |
| 截止时间、对象、事项为空或为默认兜底值 | `human_material_publish_review` |
| `publication_approval.publish_allowed == false` | `human_material_publish_review` |
| `llm_material_review_agent.review_status != "pass"` | `human_material_publish_review` |

## 7. 失败分支

| 节点 | 用户可见输出 | 记录字段 | 后续动作 |
| --- | --- | --- | --- |
| `fail_api_unavailable` | `服务暂时不可用，请稍后重试或联系管理员。` | `workflow_run_id`、目标 API、HTTP 状态、错误类型 | 不暴露堆栈，不重试 LLM |
| `fail_invalid_input` | `输入信息不完整或格式不支持，请补充后重试。` | 缺失字段名、文件类型、后端 `message` | 返回入口节点 |
| `fail_security_blocked` | `检测到不适合自动处理的敏感信息，请删除个人明细或转人工处理。` | 敏感类型、处理动作，不记录原始值 | 停止外部 LLM |
| `human_consult_handoff` | `该问题需要人工确认后答复。` | `retrieval_status`、`citations` 数量、`redacted_fields` | 人工窗口处理 |

## 8. 人工复核点

| 复核节点 | 触发条件 | 人工需要确认 |
| --- | --- | --- |
| `human_employment_data_review` | 数据质量分低、异常数据、简报质量检查未通过、明细导出风险 | 是否允许继续生成简报；是否需修正源表或补充说明 |
| `human_employment_publish_review` | 简报通过机器审核后发布前确认，或审核失败后兜底 | 核心数字、风险提示、下载链接、是否允许对外发布 |
| `human_consult_handoff` | 未命中、部分命中、敏感信息阻断或需要人工解释 | 具体答复、是否补充知识库、是否联系业务老师 |
| `human_material_publish_review` | 通知模板兜底、元数据缺失、审核失败或发布前确认 | 事项、对象、截止时间、是否补充联系人或附件 |

人工复核只展示合成或脱敏后的摘要，不展示原始敏感值。

## 9. 安全约束

- 禁止把原始 Excel 明细、姓名、学号、身份证号、手机号、邮箱、家庭住址传给外部 LLM。
- LLM 不得重新计算、四舍五入或改写后端返回的核心统计数字。
- LLM 不得虚构政策、流程、联系人、电话、地点、附件、历史同比、排名原因、领导活动。
- 咨询问答只依据 `consult_answer`、`sources_detail`、`citations` 回答；未命中或部分命中必须转人工。
- `redaction_action == "blocked"` 或 `retrieval_status == "blocked"` 时，必须停止后续 LLM 节点。
- 下载链接只回传给有权限的用户；公开部署时 `/download/{filename}` 必须受 API Token 或权限系统保护。
- Dify 日志中只记录敏感类型和处理动作，不记录原始敏感值。
- 所有样例文件、学院、数字、问题均为合成或占位符，不得替换为真实学生明细。

## 10. 可复现配置步骤

1. 在 Dify 新建 Workflow，导入或手工创建 `start_phase5`、预检条件节点和三个子流程。
2. 配置环境变量 `api_base_url`；本地调试可临时使用 `http://127.0.0.1:8010`，平台或公开部署必须替换为证据包中的 `agent.backend_base_url`，并配置 Secret 类型 `api_token`。
3. 按第 4 节创建三个 HTTP 节点，字段名与 [`API_VARIABLES.md`](/Users/lianghao/Work/学生服务中心智能体/yunliu-platform/docs/dify/API_VARIABLES.md) 保持一致。
4. 按第 5 节创建 LLM 节点，并将输出格式固定为 JSON。
5. 按第 6 节创建条件分支，所有失败分支必须先于 LLM 节点执行。
6. 用合成文件和占位问题做演练：就业分析、咨询问答、材料生成各跑一次。
7. 检查 `workflow_run_id`、API 状态、审核结果、人工复核状态均能在 Dify 运行记录中追踪。

## 11. 验收清单

- [ ] 三个 HTTP 节点均配置超时、重试、认证头和输出映射。
- [ ] 就业分析包含 `llm_brief_writer_agent` 与 `llm_brief_review_agent` 的生成审核闭环。
- [ ] 数字一致性、敏感信息和虚构内容检查均有失败分支。
- [ ] 咨询问答在未命中、部分命中、敏感信息阻断时不会调用 LLM。
- [ ] 材料生成在模板兜底或元数据缺失时进入人工复核。
- [ ] 所有样例输入均为合成或占位符。
- [ ] JSON 草案通过 `python -m json.tool docs/dify/workflow_blueprint.json` 校验。
- [ ] 工作流门禁通过 `excel_dify_project/scripts/validate_dify_workflow_blueprint.py` 校验。
