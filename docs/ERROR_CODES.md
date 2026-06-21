# 智服通错误码

本文档定义稳定错误码和 HTTP 映射。当前上传、咨询空问题、简报/通知必填字段、下载和权限类公共错误已返回 `error_code`；其他兼容链路至少返回 `status` 和 `message`。后续 worker 在补充更多 `error_code`、`request_id`、审计日志时应优先使用本表，避免 Dify 分支判断被中文文案绑定。

## 1. 错误响应格式

推荐稳定格式：

```json
{
  "status": "error",
  "error_code": "UPLOAD_FILE_TOO_LARGE",
  "message": "上传文件过大，当前限制为 20 MB。",
  "request_id": "可选，后续审计日志使用"
}
```

当前阶段 0 兼容格式：

```json
{
  "status": "error",
  "message": "上传文件过大，当前限制为 20 MB。"
}
```

兼容要求：

- Dify 分支优先判断 `error_code`。
- 若 `error_code` 缺失，可临时按 HTTP 状态码和 `message` 兜底。
- 用户可见文案放在 `message`，内部异常不应直接暴露。

## 2. HTTP 映射

| 错误码 | HTTP | 场景 | 用户可见处理建议 |
| --- | --- | --- | --- |
| `REQUEST_INVALID_JSON` | 400 | 请求体不是合法 JSON | 请检查请求体格式 |
| `REQUEST_MISSING_FIELD` | 400 | 必填字段缺失 | 请补充缺失字段 |
| `UPLOAD_FILE_MISSING` | 400 | 未收到上传文件 | 请使用 `multipart/form-data` 并传入 `excel_file` |
| `UPLOAD_EMPTY_FILE` | 400 | 上传文件为空 | 请重新选择 Excel 文件 |
| `UPLOAD_UNSUPPORTED_FILE_TYPE` | 400 | 文件扩展名不是 `.xlsx` 或 `.xls` | 请上传 Excel 文件 |
| `UPLOAD_INVALID_EXCEL_CONTENT` | 400 | 文件扩展名正确但内容不是有效 Excel | 请重新导出或上传未损坏的 Excel 文件 |
| `UPLOAD_FILE_TOO_LARGE` | 413 | 文件超过 `ZHIFUTONG_MAX_UPLOAD_MB` | 请压缩或拆分文件 |
| `EXCEL_READ_FAILED` | 400 | Pandas 无法读取 Excel | 请确认文件未损坏且格式正确 |
| `EXCEL_REQUIRED_COLUMNS_MISSING` | 422 | 缺少学院、学历、去向等必要字段 | 请检查表头或使用样例模板 |
| `EXCEL_NO_VALID_ROWS` | 422 | 没有可纳入统计的数据行 | 请检查筛选条件和原始数据 |
| `DATA_QUALITY_REQUIRED_FIELD_MISSING` | 422 | 数据质量检查发现统计必需字段缺失，无法继续 | 请补充缺失字段或使用样例模板 |
| `DATA_QUALITY_LOW_SCORE` | 200/422 | 数据质量分低于阈值；可配置为仅警告或阻断 | 请先修正质量报告中的高风险问题 |
| `DATA_QUALITY_EMPTY_VALUE_HIGH_RATIO` | 200 | 关键字段空值比例偏高 | 请核对空值较多的字段 |
| `DATA_QUALITY_UNKNOWN_COLLEGE` | 200 | 学院字段存在无法识别值 | 请核对学院名称或维护学院映射 |
| `DATA_QUALITY_UNKNOWN_DEGREE` | 200 | 学历字段存在无法识别值 | 请统一本科、硕士、博士、其他学历口径 |
| `DATA_QUALITY_UNKNOWN_DESTINATION` | 200 | 毕业去向无法匹配现有分类 | 请核对毕业去向文本或补充分类规则 |
| `DATA_QUALITY_DUPLICATE_RECORD` | 200 | 存在疑似重复记录 | 请人工复核重复行 |
| `ANOMALY_COLLEGE_LOW_IMPLEMENTATION_RATE` | 200 | 学院落实率显著偏低 | 请学院复核未落实学生跟进情况 |
| `ANOMALY_UNIMPLEMENTED_SPIKE` | 200 | 未落实人数或占比异常偏高 | 请复核原始数据和统计周期 |
| `ANOMALY_DEGREE_SCOPE_INCONSISTENT` | 200 | 学历口径与最终汇总范围不一致 | 请确认是否纳入其他学历或明确排除 |
| `EXCEL_FORMULA_INJECTION_BLOCKED` | 422 | 导出前发现危险公式且策略为阻断 | 请移除或确认危险单元格 |
| `EXCEL_FORMULA_INJECTION_ESCAPED` | 200 | 导出前发现危险公式并已转义 | 请在质量报告中查看被转义字段 |
| `BRIEF_NUMBER_MISMATCH` | 200/422 | 简报关键数字与统计结果不一致或缺失 | 请以结构化统计结果重新生成简报 |
| `BRIEF_UNSUPPORTED_COMPARISON` | 200/422 | 简报出现无依据同比、增长或下降表述 | 请删除无数据来源的对比语句 |
| `BRIEF_ATTACHMENT_MISSING` | 200 | 简报缺少附件说明 | 请补充学院签约进展表附件说明 |
| `CONSULT_EMPTY_QUESTION` | 400 | 咨询问题为空 | 请先输入学生问题 |
| `CONSULT_KNOWLEDGE_NOT_FOUND` | 200 | 知识库未命中 | 转人工核实或补充资料 |
| `NOTICE_INVALID_INPUT` | 400 | 通知字段格式不合法 | 请检查事项、对象和截止时间 |
| `NOTICE_TEMPLATE_FALLBACK` | 200 | 通知类型未命中，已回退默认模板 | 请确认是否需要新增通知类型 |
| `OUTPUT_FILE_NOT_FOUND` | 404 | 下载文件不存在或已被清理 | 请重新生成文件 |
| `OUTPUT_FILE_FORBIDDEN` | 403 | 文件不是当前会话生成或历史输出未开放 | 请重新生成文件或联系管理员 |
| `OUTPUT_INVALID_PATH` | 403 | 下载路径越界或文件名不合法 | 请使用接口返回的下载链接 |
| `OUTPUT_UNSUPPORTED_FILE_TYPE` | 403 | 下载类型不在公开白名单内 | 仅允许下载公开输出 Excel 或 DOCX |
| `AUTH_REQUIRED` | 401 | 未提供访问令牌或演示密码 | 请登录或提供令牌 |
| `AUTH_TOKEN_INVALID` | 401 | 访问令牌无效或格式不合法 | 请重新登录或检查令牌 |
| `AUTH_FORBIDDEN` | 403 | 当前角色无权限访问 | 请联系管理员开通权限 |
| `RBAC_ROLE_REQUIRED` | 403 | 当前用户缺少访问该接口所需角色 | 请联系管理员开通角色 |
| `RBAC_SCOPE_DENIED` | 403 | 当前角色不能访问该学院、文件或资源范围 | 请切换到授权范围或联系管理员 |
| `AUDIT_LOG_WRITE_FAILED` | 500 | 审计日志写入失败 | 请稍后重试或联系维护人员 |
| `AUDIT_LOG_UNAVAILABLE` | 503 | 审计日志服务不可用且当前操作要求强审计 | 请稍后重试或联系维护人员 |
| `AUDIT_LOG_QUERY_FORBIDDEN` | 403 | 当前角色无权查看审计日志 | 请联系管理员或审计员 |
| `AUDIT_EVENT_INVALID` | 500 | 服务端产生了不符合审计字段约束的事件 | 请联系维护人员 |
| `RATE_LIMITED` | 429 | 请求过于频繁 | 请稍后重试 |
| `LLM_SENSITIVE_DATA_BLOCKED` | 422 | LLM 出口发现疑似敏感个人信息 | 请脱敏后重试 |
| `INTERNAL_ERROR` | 500 | 未预期服务异常 | 请稍后重试或联系维护人员 |

## 3. 当前实现到错误码的建议映射

| 当前消息特征 | 建议错误码 | HTTP |
| --- | --- | --- |
| `未收到上传文件` | `UPLOAD_FILE_MISSING` | 400 |
| `文件格式不支持` | `UPLOAD_UNSUPPORTED_FILE_TYPE` | 400 |
| `文件内容不是有效 Excel` | `UPLOAD_INVALID_EXCEL_CONTENT` | 400 |
| `上传文件为空` | `UPLOAD_EMPTY_FILE` | 400 |
| `上传文件过大` | `UPLOAD_FILE_TOO_LARGE` | 413 |
| `服务处理失败` | `INTERNAL_ERROR` 或更细分业务错误 | 400/500 |
| `请先输入学生问题` | `CONSULT_EMPTY_QUESTION` | 400 |
| `文件不存在或已被清理` | `OUTPUT_FILE_NOT_FOUND` | 404 |
| `只允许下载本次服务会话生成的文件` | `OUTPUT_FILE_FORBIDDEN` | 403 |
| `文件路径不合法` | `OUTPUT_INVALID_PATH` | 403 |
| `该文件类型不允许下载` | `OUTPUT_UNSUPPORTED_FILE_TYPE` | 403 |

## 4. 数据质量警告码命名建议

阶段 1 的数据质量问题多数不应阻断 `/excel/analyze`，建议作为 `status=success` 响应中的 `warnings[]` 或 `abnormal_data[]` 返回。命名规则：

- `DATA_QUALITY_*`：字段、空值、未知枚举、重复记录、质量分等数据体检问题。
- `ANOMALY_*`：统计结果层面的异常发现，如学院落实率异常、未落实人数异常、学历口径不一致。
- `EXCEL_FORMULA_INJECTION_*`：Excel 公式注入拦截或转义结果。
- `level` 建议使用 `info`、`warning`、`error`。只有 `level=error` 且影响核心统计时才建议返回 HTTP 422。
- 警告码一经进入 Dify 分支，不应改名；需要调整文案时只改 `message` 和 `suggestion`。

阶段 2 的材料生成检查也应优先作为非阻断质量项返回：

- `BRIEF_*`：简报结构和内容审核，如数字不一致、无依据同比、附件缺失。
- `NOTICE_TEMPLATE_FALLBACK`：通知类型回退默认模板时提示审核，但不阻断生成。
- `PUBLICATION_APPROVAL_*`：发布审批闸门，如人工确认缺失、通知元数据不一致或敏感信息脱敏后待复核。

警告项推荐格式：

```json
{
  "code": "DATA_QUALITY_UNKNOWN_DESTINATION",
  "level": "warning",
  "message": "发现 5 条毕业去向无法识别，已归入未登记。",
  "field": "毕业去向",
  "row_numbers": [12, 31, 45],
  "suggestion": "请核对毕业去向文本或补充分类规则。"
}
```

## 5. Dify 分支建议

### Excel 上传节点

- `UPLOAD_FILE_MISSING`：提示“请重新上传 Excel 文件”。
- `UPLOAD_UNSUPPORTED_FILE_TYPE`：提示“仅支持 .xlsx 或 .xls”。
- `UPLOAD_INVALID_EXCEL_CONTENT`：提示“请确认文件未损坏，且不是伪装成 Excel 的普通文本或脚本文件”。
- `UPLOAD_FILE_TOO_LARGE`：提示当前大小限制，建议拆分。
- `EXCEL_REQUIRED_COLUMNS_MISSING`：提示下载或查看样例模板。
- `DATA_QUALITY_REQUIRED_FIELD_MISSING`：提示表头或必需字段缺失，停止生成简报。
- `DATA_QUALITY_LOW_SCORE`：根据阈值进入人工复核或继续生成但附带风险提示。
- `DATA_QUALITY_*`：汇总展示质量报告，不改变成功分支。
- `ANOMALY_*`：生成风险卡片和学院跟进建议，提示人工确认。
- `EXCEL_FORMULA_INJECTION_ESCAPED`：提示导出文件已做公式转义。
- `EXCEL_FORMULA_INJECTION_BLOCKED`：停止导出并提示清理危险单元格。
- `INTERNAL_ERROR`：进入人工处理分支。

### 咨询问答节点

- `CONSULT_EMPTY_QUESTION`：要求用户补充问题。
- `CONSULT_KNOWLEDGE_NOT_FOUND` 或 `status=not_found`：转人工核实，不进入自由问答。
- `LLM_SENSITIVE_DATA_BLOCKED`：提示用户移除姓名、学号、身份证号、手机号等个人信息。

### 下载节点

- `OUTPUT_FILE_NOT_FOUND`：提示重新生成。
- `OUTPUT_FILE_FORBIDDEN`：提示当前会话不可下载历史文件。
- `AUTH_REQUIRED` / `AUTH_TOKEN_INVALID` / `AUTH_FORBIDDEN`：提示登录或联系管理员。
- `RBAC_ROLE_REQUIRED` / `RBAC_SCOPE_DENIED`：提示切换账号、切换授权范围或联系管理员。
- `AUDIT_LOG_QUERY_FORBIDDEN`：提示当前角色无权查看审计日志。

### 审计日志与 RBAC

- `AUTH_TOKEN_INVALID`：不返回 token 内容；审计日志只记录认证失败类型。
- `RBAC_ROLE_REQUIRED`：角色不足，适用于缺少管理员、就业数据管理员、学院经办人、咨询知识管理员或审计员角色。
- `RBAC_SCOPE_DENIED`：角色存在但资源范围不足，适用于跨学院、跨会话、跨文件范围访问拒绝。
- `AUDIT_LOG_WRITE_FAILED`：审计日志写入失败但业务可降级时，可返回 500 或记录内部告警；不得在响应中暴露日志路径。
- `AUDIT_LOG_UNAVAILABLE`：强审计场景不可降级时使用，例如下载真实输出、查看审计报表或执行高风险管理操作。
- `AUDIT_LOG_QUERY_FORBIDDEN`：非审计员或非管理员尝试查看 `/audit/events`；同时写入 `rbac.denied` 审计事件。
- `AUDIT_EVENT_INVALID`：代码产生了包含敏感字段或缺少必填字段的审计事件，应视为服务端缺陷。

审计相关错误响应和审计日志均不得包含原始 Excel 明细、咨询问题全文、手机号、身份证号、学号、邮箱、姓名、token、Cookie 或 traceback。

## 6. 维护规则

- 错误码一经发布，不应改名；废弃时保留兼容说明。
- 新增错误码必须更新本文件和 API 契约示例。
- HTTP 4xx 用于用户输入、权限、文件和契约问题。
- HTTP 5xx 用于服务端未预期异常。
- 安全拦截不应返回具体敏感字段原文，只说明风险类型和处理建议。
