# 智服通错误码

本文档定义稳定错误码和 HTTP 映射。阶段 0 当前代码已有 `status` 和 `message`；后续 worker 在补充 `error_code`、`request_id`、审计日志时应优先使用本表，避免 Dify 分支判断被中文文案绑定。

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
| `UPLOAD_FILE_TOO_LARGE` | 413 | 文件超过 `ZHIFUTONG_MAX_UPLOAD_MB` | 请压缩或拆分文件 |
| `EXCEL_READ_FAILED` | 400 | Pandas 无法读取 Excel | 请确认文件未损坏且格式正确 |
| `EXCEL_REQUIRED_COLUMNS_MISSING` | 422 | 缺少学院、学历、去向等必要字段 | 请检查表头或使用样例模板 |
| `EXCEL_NO_VALID_ROWS` | 422 | 没有可纳入统计的数据行 | 请检查筛选条件和原始数据 |
| `CONSULT_EMPTY_QUESTION` | 400 | 咨询问题为空 | 请先输入学生问题 |
| `CONSULT_KNOWLEDGE_NOT_FOUND` | 200 | 知识库未命中 | 转人工核实或补充资料 |
| `NOTICE_INVALID_INPUT` | 400 | 通知字段格式不合法 | 请检查事项、对象和截止时间 |
| `OUTPUT_FILE_NOT_FOUND` | 404 | 下载文件不存在或已被清理 | 请重新生成文件 |
| `OUTPUT_FILE_FORBIDDEN` | 403 | 文件不是当前会话生成或历史输出未开放 | 请重新生成文件或联系管理员 |
| `OUTPUT_INVALID_PATH` | 403 | 下载路径越界或文件名不合法 | 请使用接口返回的下载链接 |
| `OUTPUT_UNSUPPORTED_FILE_TYPE` | 403 | 下载类型不在公开白名单内 | 仅允许下载公开输出 Excel 或 DOCX |
| `AUTH_REQUIRED` | 401 | 未提供访问令牌或演示密码 | 请登录或提供令牌 |
| `AUTH_FORBIDDEN` | 403 | 当前角色无权限访问 | 请联系管理员开通权限 |
| `RATE_LIMITED` | 429 | 请求过于频繁 | 请稍后重试 |
| `LLM_SENSITIVE_DATA_BLOCKED` | 422 | LLM 出口发现疑似敏感个人信息 | 请脱敏后重试 |
| `INTERNAL_ERROR` | 500 | 未预期服务异常 | 请稍后重试或联系维护人员 |

## 3. 当前实现到错误码的建议映射

| 当前消息特征 | 建议错误码 | HTTP |
| --- | --- | --- |
| `未收到上传文件` | `UPLOAD_FILE_MISSING` | 400 |
| `文件格式不支持` | `UPLOAD_UNSUPPORTED_FILE_TYPE` | 400 |
| `上传文件为空` | `UPLOAD_EMPTY_FILE` | 400 |
| `上传文件过大` | `UPLOAD_FILE_TOO_LARGE` | 413 |
| `服务处理失败` | `INTERNAL_ERROR` 或更细分业务错误 | 400/500 |
| `请先输入学生问题` | `CONSULT_EMPTY_QUESTION` | 400 |
| `文件不存在或已被清理` | `OUTPUT_FILE_NOT_FOUND` | 404 |
| `只允许下载本次服务会话生成的文件` | `OUTPUT_FILE_FORBIDDEN` | 403 |
| `文件路径不合法` | `OUTPUT_INVALID_PATH` | 403 |
| `该文件类型不允许下载` | `OUTPUT_UNSUPPORTED_FILE_TYPE` | 403 |

## 4. Dify 分支建议

### Excel 上传节点

- `UPLOAD_FILE_MISSING`：提示“请重新上传 Excel 文件”。
- `UPLOAD_UNSUPPORTED_FILE_TYPE`：提示“仅支持 .xlsx 或 .xls”。
- `UPLOAD_FILE_TOO_LARGE`：提示当前大小限制，建议拆分。
- `EXCEL_REQUIRED_COLUMNS_MISSING`：提示下载或查看样例模板。
- `INTERNAL_ERROR`：进入人工处理分支。

### 咨询问答节点

- `CONSULT_EMPTY_QUESTION`：要求用户补充问题。
- `CONSULT_KNOWLEDGE_NOT_FOUND` 或 `status=not_found`：转人工核实，不进入自由问答。
- `LLM_SENSITIVE_DATA_BLOCKED`：提示用户移除姓名、学号、身份证号、手机号等个人信息。

### 下载节点

- `OUTPUT_FILE_NOT_FOUND`：提示重新生成。
- `OUTPUT_FILE_FORBIDDEN`：提示当前会话不可下载历史文件。
- `AUTH_REQUIRED` / `AUTH_FORBIDDEN`：提示登录或联系管理员。

## 5. 维护规则

- 错误码一经发布，不应改名；废弃时保留兼容说明。
- 新增错误码必须更新本文件和 API 契约示例。
- HTTP 4xx 用于用户输入、权限、文件和契约问题。
- HTTP 5xx 用于服务端未预期异常。
- 安全拦截不应返回具体敏感字段原文，只说明风险类型和处理建议。
