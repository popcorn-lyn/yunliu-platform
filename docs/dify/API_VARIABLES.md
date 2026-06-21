# Dify/API 变量配置说明

本文档用于配置 Dify Workflow 的 HTTP 请求节点、变量映射、条件分支和 LLM 节点约束。核心原则：后端负责确定性统计和安全过滤，Dify 负责流程编排和表达润色。

`api_base_url` 在本地调试时可临时使用 `http://127.0.0.1:8010`；平台或公开部署必须替换为证据包中的 `agent.backend_base_url`，也就是平台插件实际调用的 HTTPS 后端地址。公开部署时请配置 `ZHIFUTONG_API_TOKEN`，并在 HTTP 请求头中传入：

```http
Authorization: Bearer <token>
```

## 一、全局约束

Dify 节点必须遵守以下规则：

- 不把原始 Excel 明细、姓名、学号、身份证号、手机号、邮箱、家庭住址等可识别个人信息传给外部 LLM。
- LLM 不得重新计算、改写或四舍五入后端返回的核心统计数字。
- LLM 不得虚构政策、流程、联系人、电话、地点、附件、历史同比、排名原因或领导活动。
- 咨询问答只能依据后端返回的知识库命中内容和引用回答；未命中、部分命中或需要人工确认时，必须转人工。
- 通知和简报的 LLM 节点只能润色语言，不得改变事项、对象、截止时间、统计口径和下载链接。
- 当 `redaction.contains_sensitive_data=true` 时，Dify 不得展示或记录原始敏感值，只能展示敏感类型和处理动作。

## 二、`POST /excel/analyze`

### 1. 节点用途

就业数据分析节点。上传就业 Excel，返回统计结果、质量提醒、异常检测、简报初稿和下载链接。

### 2. 请求配置

请求类型：`multipart/form-data`

权限要求：公开部署或启用 token 时，主流程 HTTP 节点应使用 `admin` 或 `employment_admin` 角色调用；不要用 `college_operator` 生成全量就业分析。学院经办人场景需额外传 `college_scope` 查询参数，且只返回授权学院切片。

推荐字段：

| Dify 变量 | HTTP 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- | --- |
| `excel_file` | `excel_file` | file | 是 | 就业 Excel，支持 `.xlsx`、`.xls` |

兼容字段名包括 `file`、`upload_file`、`excel`、`data`、`document`，但 Dify 工作流建议固定使用 `excel_file`。

### 3. 关键输出字段

| API 字段 | 建议 Dify 变量 | 类型 | 用途 |
| --- | --- | --- | --- |
| `status` | `excel_status` | string | 判断上传和分析是否成功 |
| `message` | `excel_message` | string | 展示分析结果或错误原因 |
| `original_filename` | `original_filename` | string | 展示用户上传文件名 |
| `original_rows` | `original_rows` | number | 原始行数 |
| `included_rows` | `included_rows` | number | 纳入统计行数 |
| `total_count` | `total_count` | number | 毕业生总数，简报和通知核心数字 |
| `implemented_count` | `implemented_count` | number | 去向落实人数 |
| `unimplemented_count` | `unimplemented_count` | number | 未落实人数 |
| `implementation_rate` | `implementation_rate` | string | 去向落实率，例如 `85.14%` |
| `employed_count` | `employed_count` | number | 就业人数 |
| `further_study_count` | `further_study_count` | number | 升学人数 |
| `abroad_count` | `abroad_count` | number | 出国出境人数 |
| `waiting_count` | `waiting_count` | number | 待就业人数 |
| `unregistered_count` | `unregistered_count` | number | 未登记人数 |
| `degree_summary` | `degree_summary` | array | 分学历汇总 |
| `top_unimplemented` | `top_unimplemented` | array | 未落实人数较多的学院 |
| `data_quality_score` | `data_quality_score` | number | 数据质量分，0-100 |
| `warnings` | `quality_warnings` | array | 非阻断质量提醒 |
| `abnormal_data` | `abnormal_data` | array | 异常检测结果 |
| `quality_report_summary` | `quality_report_summary` | object | 质量报告摘要 |
| `chart_data` | `chart_data` | object | 图表数据源 |
| `methodology_sheet` | `methodology_sheet` | string | 统计口径说明 Sheet |
| `brief_text` | `brief_text` | string | 就业简报确定性初稿 |
| `brief_template` | `brief_template` | string | 简报模板名称 |
| `brief_sections` | `brief_sections` | array | 结构化简报段落 |
| `brief_quality_checks` | `brief_quality_checks` | array | 简报质量检查 |
| `brief_data_sources` | `brief_data_sources` | array | 简报数据来源 |
| `llm_brief_prompt` | `llm_brief_prompt` | string | 已脱敏扫描的简报润色 LLM 输入 |
| `llm_brief_prompt_redaction` | `brief_prompt_redaction` | object | 简报 Prompt 脱敏结果 |
| `download_url` | `statistics_download_url` | string | 统计 Excel 下载链接 |
| `brief_download_url` | `brief_download_url` | string | 简报 Word 下载链接 |
| `output_filename` | `statistics_filename` | string | 统计 Excel 文件名 |
| `brief_filename` | `brief_filename` | string | 简报 Word 文件名 |
| `raw_detail_exported` | `raw_detail_exported` | boolean | 是否导出原始明细，安全默认 `false` |

### 4. 推荐分支

| 条件 | 动作 |
| --- | --- |
| `excel_status != "success"` | 展示 `excel_message`，要求重新上传 |
| `data_quality_score < 80` | 进入人工复核分支，展示质量提醒和异常检测 |
| `abnormal_data` 非空 | 生成学院跟进建议，但标记“需人工核实” |
| `brief_quality_checks` 有 `status != "pass"` | 不进入正式材料下载提示，先要求复核简报 |
| `excel_status == "success"` 且质量检查通过 | 展示简报、统计表和下载链接 |

### 5. 简报 LLM 节点约束

建议系统提示词追加：

```text
你只能基于输入中的 brief_text、brief_sections、brief_quality_checks、brief_data_sources 和统计字段进行语言润色。
不得改变 total_count、implemented_count、unimplemented_count、implementation_rate、degree_summary、top_unimplemented 中的任何数字或百分比。
不得新增同比、环比、历史趋势、排名原因、政策变化、领导活动、学院访谈、联系人、电话、地点或附件名。
如发现质量检查未通过，必须提示“建议人工复核后再发布”，不得替用户确认正式结论。
不得要求或展示姓名、学号、手机号、身份证号、邮箱等学生个人敏感信息。
```

## 三、`POST /notice/generate`

### 1. 节点用途

通知公文生成节点。根据事项、对象、截止时间和通知类型生成高校行政通知初稿。

### 2. 请求配置

请求类型：`application/json`

| Dify 变量 | API 字段 | 类型 | 必填 | 默认/说明 |
| --- | --- | --- | --- | --- |
| `notice_topic` | `topic` | string | 否 | 通知事项；空值时使用系统默认事项 |
| `notice_audience` | `audience` | string | 否 | 通知对象；默认“各学部、学院” |
| `notice_deadline` | `deadline` | string | 否 | 截止时间；默认“规定时间前” |
| `notice_type` | `notice_type` | string | 否 | 支持 `催报通知`、`会议通知`、`核查通知`、`情况通报`、`工作总结` |

请求示例：

```json
{
  "topic": "请各学院核查2026届毕业生就业进展数据",
  "audience": "各学部、学院",
  "deadline": "2026年6月20日17:00前",
  "notice_type": "核查通知"
}
```

### 3. 关键输出字段

| API 字段 | 建议 Dify 变量 | 类型 | 用途 |
| --- | --- | --- | --- |
| `status` | `notice_status` | string | 判断生成是否成功 |
| `notice_type` | `notice_type_resolved` | string | 后端实际采用的通知类型 |
| `notice_template.id` | `notice_template_id` | string | 模板 ID |
| `notice_template.name` | `notice_template_name` | string | 模板名称 |
| `notice_template.fallback` | `notice_template_fallback` | boolean | 是否使用兜底模板 |
| `notice_metadata.topic` | `notice_topic_resolved` | string | 实际事项 |
| `notice_metadata.audience` | `notice_audience_resolved` | string | 实际通知对象 |
| `notice_metadata.deadline` | `notice_deadline_resolved` | string | 实际截止时间 |
| `notice_metadata.generated_at` | `notice_generated_at` | string | 生成时间 |
| `notice_text` | `notice_text` | string | 通知确定性初稿 |
| `notice_redaction.contains_sensitive_data` | `notice_contains_sensitive_data` | boolean | 通知正文或元数据是否发生脱敏 |
| `publication_approval.status` | `notice_publication_status` | string | `review_required`、`approved` 或 `blocked` |
| `publication_approval.publish_allowed` | `notice_publish_allowed` | boolean | 是否允许进入正式发布 |
| `llm_prompt` | `notice_llm_prompt` | string | 已脱敏扫描的通知润色 LLM 输入 |
| `llm_prompt_redaction` | `notice_prompt_redaction` | object | 通知 Prompt 脱敏结果 |

### 4. 推荐分支

| 条件 | 动作 |
| --- | --- |
| `notice_template_fallback == true` | 提示用户确认通知类型是否正确 |
| `notice_deadline_resolved` 为空或为默认值 | 要求人工确认截止时间 |
| `notice_publish_allowed == false` | 停止正式发布，展示 `publication_approval.next_action` |
| `notice_status == "success"` | 展示通知初稿，可进入 LLM 润色 |

### 5. 通知 LLM 节点约束

建议系统提示词追加：

```text
请将 notice_text 润色为正式、简洁、清晰的高校行政通知文风。
不得改变 notice_metadata.topic、notice_metadata.audience、notice_metadata.deadline。
不得补充未提供的联系人、电话、办公地点、附件名称、会议地点、政策依据或处理流程。
不得加入学生姓名、学号、手机号、身份证号、邮箱等敏感明细。
如果输入信息不足，请用“请人工补充确认”提示，不要自行编造。
```

## 四、`POST /consult/ask`

### 1. 节点用途

学生咨询问答节点。基于知识资料检索回答，返回来源引用、脱敏状态和是否转人工。

### 2. 请求配置

请求类型：`application/json`

| Dify 变量 | API 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- | --- |
| `student_question` | `question` | string | 是 | 学生咨询问题；不应包含个人敏感明细 |

请求示例：

```json
{
  "question": "学生网签后还需要纸质三方吗？"
}
```

### 3. 关键输出字段

| API 字段 | 建议 Dify 变量 | 类型 | 用途 |
| --- | --- | --- | --- |
| `status` | `consult_status` | string | `success`、`not_found` 或 `error` |
| `retrieval_status` | `retrieval_status` | string | `hit`、`partial`、`not_found`、`blocked` |
| `answer` | `consult_answer` | string | 后端生成的依据型回答 |
| `sources` | `consult_sources` | array | 来源文件名，兼容旧字段 |
| `sources_detail` | `sources_detail` | array | 来源文件、章节标题、命中片段、分数 |
| `citations` | `citations` | array | 面向前端或 Dify 展示的引用 |
| `handoff_required` | `handoff_required` | boolean | 是否需要转人工 |
| `redaction.contains_sensitive_data` | `contains_sensitive_data` | boolean | 是否检测到敏感信息 |
| `redaction.action` | `redaction_action` | string | `none`、`redacted` 或 `blocked` |
| `redaction.redacted_fields` | `redacted_fields` | array | 敏感类型，如 `phone`、`student_id`、`id_card`、`email` |
| `llm_prompt` | `consult_llm_prompt` | string | 咨询润色 LLM 输入 |

### 4. 推荐分支

| 条件 | 动作 |
| --- | --- |
| `consult_status == "error"` | 提示用户补充有效问题 |
| `retrieval_status == "blocked"` | 停止调用 LLM，提示删除敏感信息或转人工 |
| `redaction_action == "blocked"` | 停止调用 LLM，转人工 |
| `retrieval_status == "not_found"` | 不生成自动答复，提示人工确认或补充知识库 |
| `retrieval_status == "partial"` | 可给出谨慎提示，但必须标记人工复核 |
| `handoff_required == true` | 转人工，不让 LLM 编造确定性答复 |
| `retrieval_status == "hit"` 且 `citations` 非空 | 可直接展示或进入 LLM 轻度润色 |

### 5. 咨询 LLM 节点约束

建议系统提示词追加：

```text
你是高校学生服务中心咨询助手，只能依据 consult_answer、sources_detail、citations 和 consult_llm_prompt 中给出的资料回答。
不得编造学校政策、办事流程、电话、地点、系统入口、办理时限或例外规则。
必须保留来源意识：回答末尾简要列出来源文件或章节。
当 retrieval_status 不是 hit，或 handoff_required 为 true 时，不得给出确定性答复，只能建议转人工或补充资料。
不得接收、复述或保存学生姓名、学号、身份证号、手机号、邮箱、家庭住址等个人敏感明细。
如果 redaction.contains_sensitive_data 为 true，只能说明“已脱敏处理”，不得追问或还原原始敏感值。
```

## 五、下载链接使用

`/excel/analyze` 会返回两个主要下载链接：

| 字段 | 文件类型 | 用途 |
| --- | --- | --- |
| `download_url` | `.xlsx` | 统计 Excel，包含汇总、质量报告、异常检测、图表数据和脱敏明细 |
| `brief_download_url` | `.docx` | 就业工作简报 Word 初稿 |

Dify 通常不需要直接解析 `/download/{filename}` 的二进制响应，只需把 `download_url` 和 `brief_download_url` 返回给用户。公开部署时，下载链接必须受 API Token 或后续权限系统保护。

## 六、推荐 Dify 工作流骨架

1. 开始节点：接收 `excel_file`、可选 `notice_topic`、`notice_audience`、`notice_deadline`、`student_question`。
2. HTTP 节点：调用 `/excel/analyze`。
3. 条件节点：根据 `data_quality_score`、`warnings`、`abnormal_data` 判断是否人工复核。
4. LLM 节点：仅润色 `brief_text`，并执行数字一致性约束。
5. HTTP 节点：调用 `/notice/generate`，生成学院核查或催报通知。
6. LLM 节点：仅润色 `notice_text`，保留事项、对象和截止时间。
7. HTTP 节点：调用 `/notice/review`，只有 `publication_approval.publish_allowed=true` 才允许进入正式发布。
8. HTTP 节点：调用 `/consult/ask`，回答学生咨询。
9. 条件节点：根据 `retrieval_status`、`handoff_required` 和 `redaction_action` 判断直接答复或转人工。
10. 结束节点：返回简报摘要、质量提醒、通知初稿、发布审批状态、咨询答复、统计表下载链接和简报下载链接。

## 七、审核节点检查项

简报审核：

- `total_count`、`implemented_count`、`unimplemented_count`、`implementation_rate` 是否与 `brief_text` 一致。
- 是否出现输入中没有的同比、历史趋势、政策变化或主观原因解释。
- 是否包含姓名、学号、手机号、身份证号、邮箱等敏感明细。
- `brief_quality_checks` 是否全部通过。

通知审核：

- 通知对象、事项、截止时间是否与 `notice_metadata` 一致。
- 是否新增未提供的电话、地点、联系人或附件名。
- 是否符合通知类型的基本文风。
- `publication_approval.publish_allowed` 是否为 `true`；为 `false` 时不得正式发布。

咨询审核：

- `retrieval_status` 是否为 `hit`。
- `citations` 或 `sources_detail` 是否非空。
- 是否复述了来源中没有的流程或政策。
- 是否触发了 `redaction` 或 `handoff_required`。

## 八、阶段 5 工作流蓝图互链

阶段 5 的可复现多智能体工作流骨架见 [`WORKFLOW_BLUEPRINT.md`](WORKFLOW_BLUEPRINT.md)，结构化 JSON 草案见 [`workflow_blueprint.json`](workflow_blueprint.json)。本文件继续作为 HTTP 节点字段映射和 LLM 变量约束来源；蓝图文件引用本文件，不重复替代 API 契约。
