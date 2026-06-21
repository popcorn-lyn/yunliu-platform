# 智服通 API 契约

本文档固化阶段 0 的核心接口契约，供前端、Dify Workflow、测试和后续 worker 使用。字段名应保持向后兼容；新增字段可以追加，但不应随意改名或删除。

## 1. 通用约定

### 基础信息

- 默认本地地址：`http://127.0.0.1:8010`
- 响应格式：JSON，下载接口除外。
- 上传格式：`multipart/form-data`
- JSON 请求：`Content-Type: application/json`
- 当前认证：`ZHIFUTONG_API_TOKEN` 留空时保持本地演示兼容；配置后，平台插件接口、Prompt 处理接口、上传、文件列表、下载、接口文档和审计查询需要访问令牌。
- 请求追踪：客户端可传 `X-Request-ID`；未传时服务端自动生成，并在响应头 `X-Request-ID` 返回。
- 审计日志：开启 `ZHIFUTONG_AUDIT_LOG_ENABLED` 后，敏感操作写入 JSONL 审计事件；日志只记录计数、状态、文件哈希和脱敏类型，不记录原始学生明细、咨询问题全文或 token。

### 认证方式

配置 `ZHIFUTONG_API_TOKEN` 后，可任选一种方式传入：

```http
Authorization: Bearer <token>
X-API-Token: <token>
```

也支持本地演示用查询参数：

```text
?api_token=<token>
```

公开部署时不建议把 token 放入 URL；业务响应中的 `download_url`、`brief_download_url` 和 `files[].download_url` 必须保持为不含 query/fragment/token 的干净下载路径，前端通过 `Authorization` 请求实际文件。

### 角色方式

基础 RBAC 使用角色枚举控制高风险接口。当前演示版支持通过可信网关、反向代理或本地演示 header 传入角色：

```http
X-Zhifutong-Role: auditor
```

支持角色：`admin`、`employment_admin`、`college_operator`、`consult_admin`、`auditor`。未传角色时使用 `ZHIFUTONG_DEFAULT_ROLE`，默认 `employment_admin`。公开部署时必须配置 `ZHIFUTONG_API_TOKEN`。启用 API token 后，服务默认忽略客户端自传的角色 header；只有在可信代理已剥离外部同名 header 并重新注入角色时，才可设置 `ZHIFUTONG_TRUST_PROXY_HEADERS=1` 接受这些 header。

### 资源范围方式

阶段 6 已加入学院行级分析授权和文件级资源范围雏形。可信网关或本地演示可传入：

```http
X-Zhifutong-Resource-Scope: college:computer:2026
```

- `admin` 和 `employment_admin` 可查看和下载已登记的授权输出文件。
- `college_operator` 可在提供授权学院范围后调用 `/excel/analyze`，后端只统计授权学院行。
- `college_operator` 只能查看和下载与 `X-Zhifutong-Resource-Scope` 匹配的授权输出文件。
- 输出文件的安全授权元数据会写入 `outputs/.generated_files_registry.json`，用于服务重启后恢复文件级资源范围；该 registry 不记录原始上传文件名或学生明细，且不会进入 Git。加载时会按实际存在的输出文件自动裁剪，避免保留已清理文件的授权记录。
- 中文学院名建议通过 `?college_scope=计算机学院` 查询参数传入；header 更适合 ASCII 范围标识。
- 资源范围原文不会写入审计日志；审计只保留范围哈希、长度和是否存在。
- 启用 API token 后，资源范围 header 和授权查询参数默认不参与授权；公开部署时角色和资源范围都应由可信身份层注入，并设置 `ZHIFUTONG_TRUST_PROXY_HEADERS=1` 后才会生效。

### 通用成功响应

```json
{
  "status": "success"
}
```

部分状态接口使用：

```json
{
  "status": "ok"
}
```

### 通用错误响应

公开错误响应至少包含 `status` 和 `message`。上传、咨询空问题、简报/通知必填字段、下载和权限类公共错误会返回稳定 `error_code`，供平台/Dify 分支判断：

```json
{
  "status": "error",
  "error_code": "UPLOAD_UNSUPPORTED_FILE_TYPE",
  "message": "可展示给用户的错误说明"
}
```

后续新增链路也应优先复用同样的稳定错误响应：

```json
{
  "status": "error",
  "error_code": "UPLOAD_UNSUPPORTED_FILE_TYPE",
  "message": "文件格式不支持，请上传 .xlsx 或 .xls 文件。",
  "request_id": "可选，后续审计日志使用"
}
```

错误码定义见 `docs/ERROR_CODES.md`。

## 2. GET /healthz 和 /readyz

用于容器、部署平台和反向代理做轻量健康检查。两个接口不需要业务 token，不返回敏感配置或文件路径。

### GET /healthz

存活探针，只说明进程已启动并能响应 HTTP 请求。

```json
{
  "status": "ok",
  "service": "智服通学生服务中心智能办公系统",
  "version": "3.1.0"
}
```

### GET /readyz

就绪探针，确认演示样例、静态工作台、Vue 构建产物及其引用资源、输出目录和审计日志目录可用。全部通过时返回 HTTP 200；任一失败时返回 HTTP 503。

```json
{
  "status": "ready",
  "service": "智服通学生服务中心智能办公系统",
  "version": "3.1.0",
  "checks": [
    {"id": "sample_data", "label": "脱敏就业样例数据", "status": "pass"},
    {"id": "frontend_build", "label": "Vue 工作台构建产物", "status": "pass", "details": {"findings": []}}
  ],
  "api_auth_enabled": true
}
```

## 3. GET /api/status

用于健康检查、Dify HTTP 节点连通性测试和演示页启动检查。

### 请求

```http
GET /api/status
```

### 成功响应

```json
{
  "status": "ok",
  "message": "智服通学生服务中心智能办公系统已启动",
  "version": "3.1.0",
  "health": "/healthz",
  "readiness": "/readyz",
  "docs": "/docs",
  "upload_api": "/excel/analyze",
  "files_api": "/files",
  "max_upload_size_mb": 20,
  "api_auth_enabled": true,
  "historical_outputs_exposed": false,
  "output_ttl_hours": 24,
  "audit_retention_days": 30,
  "raw_detail_export_enabled": false
}
```

### Dify 使用字段

- `status`：判断服务是否可用。
- `version`：记录演示或工作流运行的后端版本。
- `max_upload_size_mb`：用于提示用户上传限制。
- `api_auth_enabled`：最终远程冒烟要求为 `true`，证明公开部署已经启用 API token。
- `historical_outputs_exposed`：最终远程冒烟要求为 `false`，证明公开部署不会展示历史输出目录。
- `output_ttl_hours`：最终远程冒烟要求为 `1..168`，证明输出文件留存时间受控。
- `audit_retention_days`：最终远程冒烟要求为 `1..365`，证明审计日志留存配置有效。
- `raw_detail_export_enabled`：最终远程冒烟要求为 `false`，证明公开部署不会导出原始学生明细。

### 失败样例

服务不可达时由 Dify HTTP 节点捕获网络错误，不进入 FastAPI JSON 响应。

## 4. GET /audit/events

查询已脱敏审计日志。该接口必须配置并通过 `ZHIFUTONG_API_TOKEN`；只有 `admin` 和 `auditor` 角色可以访问。

### 请求

```http
GET /audit/events?event=files.list&limit=50
Authorization: Bearer <token>
X-Zhifutong-Role: auditor
```

| 参数 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `event` | string | 否 | 只返回指定事件类型，例如 `files.list`、`consult.ask` |
| `limit` | number | 否 | 返回最近 N 条，范围 1-200，默认 50 |

### 成功响应

```json
{
  "status": "success",
  "count": 1,
  "event_filter": "files.list",
  "limit": 50,
  "events": [
    {
      "timestamp": "2026-06-15T12:00:00",
      "event": "files.list",
      "request_id": "audit-demo-001",
      "status_code": 200,
      "actor": "authenticated",
      "role": "auditor",
      "method": "GET",
      "path": "/files",
      "metadata": {
        "count": 0,
        "scope": "current_session"
      }
    }
  ]
}
```

### 安全约束

- 返回内容不得包含 token、Cookie、原始学生明细、咨询问题全文、上传原始文件名或本地绝对敏感路径。
- 文件名只允许以 `name_hash`、`suffix`、`name_length` 等安全摘要形式出现。
- 非 `admin` / `auditor` 角色返回 403，并产生 `rbac.denied` 审计事件。

## 5. GET /audit/summary

查询已脱敏审计日志的聚合摘要。该接口必须配置并通过 `ZHIFUTONG_API_TOKEN`；只有 `admin` 和 `auditor` 角色可以访问。

### 请求

```http
GET /audit/summary?window_days=7
Authorization: Bearer <token>
X-Zhifutong-Role: auditor
```

| 参数 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `window_days` | number | 否 | 统计最近 N 天，范围 1-90，默认 7 |

### 成功响应

```json
{
  "status": "success",
  "window_days": 7,
  "total_events": 3,
  "earliest_timestamp": "2026-06-15T12:00:00",
  "latest_timestamp": "2026-06-15T12:02:00",
  "by_event": [
    {"key": "files.list", "count": 1},
    {"key": "consult.ask", "count": 1},
    {"key": "auth.failed", "count": 1}
  ],
  "by_status_code": [
    {"key": "200", "count": 2},
    {"key": "401", "count": 1}
  ],
  "by_actor": [
    {"key": "authenticated", "count": 2},
    {"key": "token_invalid_or_missing", "count": 1}
  ],
  "by_role": [
    {"key": "auditor", "count": 2},
    {"key": "unknown", "count": 1}
  ],
  "top_paths": [
    {"key": "/files", "count": 1}
  ],
  "denied_events": [
    {"key": "auth.failed", "count": 1}
  ]
}
```

### 安全约束

- 摘要只返回事件、状态码、actor、role、path 和拒绝类事件的计数，不返回任何审计 `metadata` 原文。
- 返回内容不得包含 token、Cookie、原始学生明细、咨询问题全文、上传原始文件名或本地绝对敏感路径。
- 非 `admin` / `auditor` 角色返回 403，并产生 `rbac.denied` 审计事件。
- 成功查询产生 `audit.summary.view` 审计事件，只记录窗口天数和摘要总数。

## 6. GET /demo/status

用于阶段 4 工作台演示模式。该接口不读取学生数据，只返回演示步骤、脱敏样例地址和安全提示，方便前端或 Dify 做 5 分钟演示引导。

### 请求

```http
GET /demo/status
```

### 成功响应

```json
{
  "status": "ready",
  "mode": "demo",
  "sample_data_url": "/sample-data/employment.xlsx",
  "steps": [
    {"id": "analysis", "label": "上传脱敏样例并生成统计表"},
    {"id": "brief", "label": "查看就业简报初稿和 LLM 润色提示"},
    {"id": "notice", "label": "生成催报或核查通知"},
    {"id": "qa", "label": "咨询问答返回引用来源"},
    {"id": "files", "label": "下载本次生成文件"}
  ],
  "privacy": [
    "样例数据为脱敏合成数据。",
    "默认不导出原始明细。",
    "简报、通知和咨询 Prompt 会在进入外部 LLM 前脱敏。"
  ]
}
```

### Dify 使用字段

- `sample_data_url`：前端一键载入脱敏样例的下载地址。
- `steps[]`：演示模式导航顺序。
- `privacy[]`：演示讲解时可展示的隐私保护提示。

## 7. GET /sample-data/employment.xlsx

下载仓库内置脱敏就业样例数据，用于本地演示和测试。该文件为合成样例，不包含真实学生个人信息。

### 请求

```http
GET /sample-data/employment.xlsx
```

### 成功响应

返回 Excel 二进制文件：

```http
Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet
Content-Disposition: attachment; filename="employment_sample_anonymized.xlsx"
```

## 8. POST /excel/analyze

上传就业 Excel，生成统计表、就业简报初稿和 Dify/LLM 可使用的结构化字段。

兼容路径：`POST /excel/daily-dispatch`。

权限要求：配置 token 后，`admin` 和 `employment_admin` 可生成全量就业分析；`college_operator` 必须提供授权学院范围，例如 `college_scope=计算机学院`，后端只统计授权学院行，并返回 `data_scope=college_scope`。

### 请求

`multipart/form-data`，推荐字段名：

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `excel_file` | file | 是 | 就业数据 Excel，支持 `.xlsx`、`.xls` |

兼容上传字段名：`file`、`upload_file`、`excel`、`data`、`document`。为了 Dify 稳定接入，推荐固定使用 `excel_file`。

### 成功响应

```json
{
  "status": "success",
  "message": "毕业去向统计与就业简报初稿生成完成",
  "received_field": "excel_file",
  "received_fields": ["excel_file"],
  "original_filename": "就业数据样例.xlsx",
  "data_scope": "all",
  "scope_limited": false,
  "authorized_colleges": [],
  "authorized_college_count": 0,
  "original_rows": 1200,
  "included_rows": 1198,
  "college_count": 28,
  "degree_count": 3,
  "total_count": 1198,
  "employed_count": 720,
  "further_study_count": 260,
  "abroad_count": 40,
  "waiting_count": 150,
  "unregistered_count": 28,
  "implemented_count": 1020,
  "unimplemented_count": 178,
  "implementation_rate": "85.14%",
  "data_quality_score": 92,
  "warnings": [
    {
      "code": "DATA_QUALITY_EMPTY_DESTINATION",
      "level": "warning",
      "message": "检测到 1 条空毕业去向。",
      "issue_type": "空毕业去向",
      "count": 1
    }
  ],
  "abnormal_data": [
    {
      "anomaly_type": "学院落实率极低",
      "severity": "high",
      "dimension": "现代服务学院",
      "metric": "去向落实率",
      "value": 0,
      "threshold": "< 30%",
      "message": "现代服务学院 去向落实率为 0.00%，明显低于预警阈值。",
      "suggestion": "建议学院复核未落实学生跟进情况。"
    }
  ],
  "quality_report_summary": {
    "score": 92,
    "total_issues": 6,
    "blocking_issues": 0,
    "warning_issues": 6,
    "top_issue_types": ["未知学历", "去向分类未命中"]
  },
  "chart_data": {
    "overall": [
      {
        "category": "去向落实率",
        "series": "比例",
        "value": 0.8514,
        "value_display": "85.14%",
        "sort_order": 4
      }
    ],
    "college_ranking": [
      {
        "category": "示例学院",
        "series": "去向落实率",
        "value": 0.8,
        "value_display": "80.00%",
        "sort_order": 1
      }
    ],
    "degree_distribution": [
      {
        "category": "本科",
        "series": "人数",
        "value": 600,
        "value_display": "600",
        "sort_order": 1
      }
    ],
    "top_unimplemented": [
      {
        "category": "示例学院",
        "series": "未落实人数",
        "value": 20,
        "value_display": "20",
        "sort_order": 1
      }
    ]
  },
  "methodology_sheet": "统计口径说明",
  "degree_summary": [
    {
      "学历": "本科",
      "就业": 320,
      "升学": 150,
      "出国出境": 30,
      "待就业": 80,
      "未登记": 20,
      "小计": 600,
      "去向落实人数": 500,
      "未落实人数": 100,
      "去向落实率": "83.33%"
    }
  ],
  "top_unimplemented": [
    {
      "学院名称": "示例学院",
      "未落实人数": 20,
      "去向落实率": "80.00%"
    }
  ],
  "download_url": "http://127.0.0.1:8010/download/毕业去向正式统计_20260615_103000_ab12cd34.xlsx",
  "output_filename": "毕业去向正式统计_20260615_103000_ab12cd34.xlsx",
  "brief_text": "就业工作简报初稿正文",
  "brief_template": "就业进展情况通报模板",
  "brief_sections": [
    {
      "section": "progress",
      "title": "一、2026届毕业生就业工作进展情况",
      "content": "1.毕业生去向落实情况..."
    }
  ],
  "brief_quality_checks": [
    {
      "check": "数字一致性",
      "target": "毕业生总数",
      "status": "pass",
      "message": "关键数字已在简报中出现。"
    }
  ],
  "brief_data_sources": [
    "overall_summary",
    "final_summary_report",
    "college_summary",
    "unimplemented_summary"
  ],
  "brief_download_url": "http://127.0.0.1:8010/download/就业工作简报初稿_20260615_103000_ab12cd34.docx",
  "brief_filename": "就业工作简报初稿_20260615_103000_ab12cd34.docx",
  "llm_brief_prompt": "请依据下方统计数据和简报初稿进行润色...",
  "llm_brief_prompt_redaction": {
    "contains_sensitive_data": false,
    "action": "none",
    "redacted_fields": []
  },
  "raw_detail_exported": false,
  "sheets": [
    "最终汇总报表",
    "学院学历去向统计",
    "总体汇总",
    "学历汇总",
    "学院汇总",
    "未落实提醒",
    "统计口径说明",
    "数据质量报告",
    "异常检测",
    "图表数据",
    "脱敏明细_含分类"
  ]
}
```

### 阶段 1 追加字段

阶段 1 字段只做追加，不改变阶段 0 已有字段含义。Dify、前端和测试应允许这些字段缺失，以兼容旧服务版本；新服务返回时应优先消费这些字段。

| 字段 | 类型 | 说明 | 兼容要求 |
| --- | --- | --- | --- |
| `data_quality_score` | number | 数据质量总分，建议 0-100，越高代表可直接用于统计和简报的可信度越高 | 可缺省；缺省时不阻断旧流程 |
| `warnings` | array | 非阻断质量问题列表，如空值、未知学历、去向未命中、重复疑似记录 | 只追加，不替代 `status=success` |
| `abnormal_data` | array | 异常检测结果，如学院落实率异常、未落实人数异常、学历口径不一致 | 不应包含可识别个人信息 |
| `quality_report_summary` | object/string | 质量报告摘要，可用于 Dify 生成风险提示或审核结论 | 推荐 object；旧调用方可按字符串展示兜底 |
| `chart_data` | object | 图表 Sheet 或前端图表的结构化数据，至少覆盖总体落实率、学院排名、学历分布、未落实 Top N | 字段内部可继续追加图表系列 |
| `methodology_sheet` | string/object | 输出 Excel 中统计口径说明 Sheet 的名称或摘要 | 推荐值为 `统计口径说明` |

`warnings[]` 建议结构：

```json
{
  "code": "DATA_QUALITY_UNKNOWN_DESTINATION",
  "level": "warning",
  "message": "发现 5 条毕业去向无法识别，已归入未登记。",
  "issue_type": "无法识别去向",
  "count": 5
}
```

`abnormal_data[]` 建议结构：

```json
{
  "anomaly_type": "学院落实率极低",
  "severity": "high",
  "dimension": "示例学院",
  "metric": "去向落实率",
  "value": 0.25,
  "threshold": "< 30%",
  "message": "示例学院 去向落实率为 25.00%，明显低于预警阈值。",
  "suggestion": "建议学院复核未落实学生跟进情况。"
}
```

阶段 1 输出 Excel 建议在既有 Sheet 后追加以下 Sheet，不改名、不删除旧 Sheet：

- `统计口径说明`：说明就业、升学、出国出境、待就业、未登记、其他学历等归类规则。
- `质量报告`：列出问题类型、字段、行号、严重级别、处理建议和是否影响统计。
- `图表数据`：提供总体落实率、学院排名、学历分布、未落实 Top N 等图表源数据。

### Dify 使用字段

- `total_count`、`implemented_count`、`unimplemented_count`、`implementation_rate`：简报、播报和审核节点的核心数字。
- `degree_summary`：分学历分析节点输入。
- `top_unimplemented`：学院跟进建议节点输入。
- `data_quality_score`、`quality_report_summary`：审核节点判断“是否可直接生成简报”的输入。
- `warnings`：展示给数据管理员的非阻断质量提醒。
- `abnormal_data`：生成学院跟进建议、风险卡片和人工复核分支的输入。
- `chart_data`：前端图表预览、Dify 卡片和图表 Sheet 的数据源。
- `methodology_sheet`：提示用户在输出 Excel 中查看统计口径说明。
- `brief_text`：确定性简报初稿，可直接展示给用户。
- `brief_template`：当前使用的简报模板名称。
- `brief_sections`：结构化简报段落，供 Dify 分段审核、前端预览或局部重写。
- `brief_quality_checks`：数字一致性、虚构同比、附件完整性等确定性检查结果。
- `brief_data_sources`：简报可追溯的数据来源列表。
- `llm_brief_prompt`：已做敏感信息扫描和脱敏的 LLM 润色节点输入。
- `llm_brief_prompt_redaction`：简报 Prompt 脱敏结果，只返回是否命中、处理动作和敏感类型，不返回原始敏感值。
- `download_url`、`brief_download_url`：最终材料下载链接。
- `output_filename`、`brief_filename`：后续 `/download/{filename}` 或 `/files` 对账使用。
- `data_scope`、`scope_limited`、`authorized_colleges`：判断当前结果是全量统计还是学院授权切片。
- `raw_detail_exported`：判断输出 Excel 是否包含原始明细；安全默认值为 `false`。

### 失败响应

未上传文件：

```json
{
  "status": "error",
  "error_code": "UPLOAD_FILE_MISSING",
  "message": "未收到上传文件。后端实际收到的字段名为：[]。请检查请求 Body 是否为 multipart/form-data，文件字段是否正确传入。"
}
```

文件类型不支持：

```json
{
  "status": "error",
  "error_code": "UPLOAD_UNSUPPORTED_FILE_TYPE",
  "message": "文件格式不支持：students.csv。请上传 .xlsx 或 .xls 文件。"
}
```

文件内容不是有效 Excel：

```json
{
  "status": "error",
  "error_code": "UPLOAD_INVALID_EXCEL_CONTENT",
  "message": "文件内容不是有效 Excel，请上传未损坏的 .xlsx 或 .xls 文件。"
}
```

文件过大：

```json
{
  "status": "error",
  "error_code": "UPLOAD_FILE_TOO_LARGE",
  "message": "上传文件过大，当前限制为 20 MB。"
}
```

当前上传链路已稳定返回 `UPLOAD_FILE_MISSING`、`UPLOAD_UNSUPPORTED_FILE_TYPE`、`UPLOAD_INVALID_EXCEL_CONTENT`、`UPLOAD_FILE_TOO_LARGE`。公共错误链路也已覆盖 `REQUEST_MISSING_FIELD`、`CONSULT_EMPTY_QUESTION`、`OUTPUT_FILE_NOT_FOUND`、`OUTPUT_FILE_FORBIDDEN`、`OUTPUT_INVALID_PATH`、`OUTPUT_UNSUPPORTED_FILE_TYPE` 和 `RBAC_SCOPE_DENIED`。

## 9. POST /consult/ask

面向 Dify 的稳定契约名，用于学生咨询问答。

当前实现路径：`POST /consult/ask`。阶段 0 接入时可直接调用 `/consult/ask`；后续如新增 `/consult` 应保持本文档字段兼容。

### 请求

```json
{
  "question": "学生网签后还能申请纸质三方吗？"
}
```

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `question` | string | 是 | 学生咨询问题，不应包含姓名、学号、手机号等敏感个人信息 |

### 成功响应

```json
{
  "status": "success",
  "retrieval_status": "hit",
  "answer": "根据现有业务资料，可按以下口径答复...",
  "sources": ["20250407-值班常见问题及业务流程.docx"],
  "sources_detail": [
    {
      "source_file": "20250407-值班常见问题及业务流程.docx",
      "section_title": "网上签约业务办理",
      "snippet": "命中的业务流程片段，长度建议控制在 200 字以内。",
      "score": 0.82
    }
  ],
  "citations": [
    {
      "source_file": "20250407-值班常见问题及业务流程.docx",
      "section_title": "网上签约业务办理",
      "snippet": "命中的业务流程片段，长度建议控制在 200 字以内。"
    }
  ],
  "redaction": {
    "contains_sensitive_data": false,
    "action": "none",
    "redacted_fields": []
  },
  "handoff_required": false,
  "llm_prompt": "你是高校学生服务中心咨询助手。请只依据下面的业务资料回答学生问题..."
}
```

### 阶段 3 追加字段

阶段 3 字段只做追加，不改变阶段 0 已有字段含义。Dify 和前端应优先使用 `sources_detail` 或 `citations` 展示引用；旧服务只返回 `sources` 时可以降级展示来源文件名。

| 字段 | 类型 | 说明 | 安全要求 |
| --- | --- | --- | --- |
| `retrieval_status` | string | 检索状态，建议取值：`hit`、`partial`、`not_found`、`blocked` | `not_found` 必须进入人工核实分支；`blocked` 不进入外部 LLM |
| `sources_detail` | array | 结构化来源，包含来源文件、章节标题、命中片段、可选分数 | 命中片段不得包含学生个人敏感信息 |
| `citations` | array | 面向前端或 Dify 的轻量引用数组，可与 `sources_detail` 同源 | 每条回答至少 1 条引用；未命中为空数组 |
| `redaction` | object | 输入和输出脱敏/阻断结果，如是否含敏感信息、处理动作和字段类型 | 不返回原始敏感值，只返回类型和处理动作 |
| `handoff_required` | boolean | 是否需要转人工 | `not_found`、`partial` 或敏感信息阻断时建议为 `true` |

`sources_detail[]` 建议结构：

```json
{
  "source_file": "2026届网上签约业务办理说明.docx",
  "section_title": "网上签约流程",
  "snippet": "学生在系统中确认签约信息后，按学校最新就业网要求办理后续手续。",
  "score": 0.82,
  "chunk_id": "consult:online-sign:001"
}
```

`redaction` 建议结构：

```json
{
  "contains_sensitive_data": true,
  "action": "redacted",
  "redacted_fields": ["phone", "student_id"],
  "message": "已在进入外部 LLM 前对问题中的个人敏感信息做脱敏处理。"
}
```

### 未命中响应

```json
{
  "status": "not_found",
  "retrieval_status": "not_found",
  "answer": "暂未在现有咨询资料中检索到足够匹配的内容。建议补充对应办事指南，或转人工确认后再答复学生。",
  "sources": [],
  "sources_detail": [],
  "citations": [],
  "handoff_required": true,
  "redaction": {
    "contains_sensitive_data": false,
    "action": "none",
    "redacted_fields": []
  },
  "llm_prompt": "你是高校学生服务中心咨询助手..."
}
```

### 敏感信息脱敏响应

咨询问题中出现姓名、学号、身份证号、手机号、邮箱、家庭住址等可识别个人信息时，服务必须在进入外部 LLM 前阻断或脱敏。当前实现对手机号、身份证号、学号、邮箱等结构化标识默认脱敏；高风险场景后续可配置为阻断并提示用户删除个人信息后重试。

```json
{
  "status": "success",
  "retrieval_status": "hit",
  "answer": "根据现有业务资料，可按以下口径答复...",
  "sources": ["推荐表补办.md"],
  "sources_detail": [
    {
      "source_file": "推荐表补办.md",
      "section_title": "推荐表补办",
      "snippet": "推荐表遗失后，可在就业网提交补办申请...",
      "score": 42
    }
  ],
  "citations": [
    {
      "source_file": "推荐表补办.md",
      "section_title": "推荐表补办",
      "snippet": "推荐表遗失后，可在就业网提交补办申请..."
    }
  ],
  "handoff_required": false,
  "redaction": {
    "contains_sensitive_data": true,
    "action": "redacted",
    "redacted_fields": ["phone", "student_id"]
  }
}
```

### 失败响应

```json
{
  "status": "error",
  "message": "请先输入学生问题。"
}
```

### Dify 使用字段

- `answer`：可直接展示的规则检索答案。
- `sources`：兼容旧字段，只展示来源文件名。
- `sources_detail` / `citations`：阶段 3 首选引用字段，展示来源文件、章节或命中片段。
- `retrieval_status`：控制 Dify 分支；`hit` 可继续润色，`partial` 建议人工复核，`not_found` 必须转人工，`blocked` 不得进入外部 LLM。
- `redaction`：判断是否发生敏感信息阻断或脱敏；不得把原始敏感值交给 LLM 节点。
- `handoff_required`：为 `true` 时，Dify 应停止自动答复并转人工或补充知识库。
- `llm_prompt`：咨询回答 LLM 节点输入。
- `status=not_found`：必须走人工核实或资料补充分支，不允许 LLM 自行编造。

## 10. POST /notice/generate

面向 Dify 的稳定契约名，用于通知生成。

当前实现路径：`POST /notice/generate`。阶段 0 接入时可直接调用 `/notice/generate`；后续如新增 `/notice` 应保持本文档字段兼容。

### 请求

```json
{
  "topic": "报送2026届毕业生就业进展数据",
  "audience": "各学部、学院",
  "deadline": "2026年6月20日17:00前",
  "notice_type": "核查通知"
}
```

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `topic` | string | 否 | 通知事项，空值时使用默认事项 |
| `audience` | string | 否 | 通知对象，空值时默认为“各学部、学院” |
| `deadline` | string | 否 | 截止时间，空值时默认为“规定时间前” |
| `notice_type` | string | 否 | 通知类型，支持 `催报通知`、`会议通知`、`核查通知`、`情况通报`、`工作总结`；未知类型回退到 `催报通知` |

### 成功响应

```json
{
  "status": "success",
  "notice_type": "核查通知",
  "notice_template": {
    "id": "notice.check.v1",
    "name": "核查通知",
    "description": "用于组织数据、材料或工作落实情况核查。",
    "fallback": false
  },
  "notice_metadata": {
    "topic": "报送2026届毕业生就业进展数据",
    "audience": "各学部、学院",
    "deadline": "2026年6月20日17:00前",
    "generated_at": "2026-06-15T10:30:00"
  },
  "notice_text": "关于开展报送2026届毕业生就业进展数据核查工作的通知...",
  "notice_redaction": {
    "contains_sensitive_data": false,
    "action": "none",
    "redacted_fields": []
  },
  "publication_approval": {
    "schema_version": "zhifutong.publication_approval.v1",
    "status": "review_required",
    "publish_allowed": false,
    "reviewer_confirmed": false,
    "checks": [
      {
        "id": "human_review",
        "label": "人工复核",
        "status": "pending",
        "severity": "high",
        "message": "正式发布前必须由负责老师确认。"
      }
    ],
    "next_action": "由负责老师人工复核后再确认发布。"
  },
  "llm_prompt": "请将以下通知初稿润色为高校行政通知文风...",
  "llm_prompt_redaction": {
    "contains_sensitive_data": false,
    "action": "none",
    "redacted_fields": []
  }
}
```

### Dify 使用字段

- `notice_text`：确定性通知初稿。
- `notice_type`、`notice_template`：模板类型和元信息，用于 Dify 分支和前端展示。
- `notice_metadata`：事项、对象、截止时间和生成时间，便于审核节点校验。
- `notice_redaction`：通知正文和元数据的脱敏摘要；如果发生脱敏，发布前必须人工确认。
- `publication_approval`：发布审批闸门，`publish_allowed=false` 时不得直接发布或作为正式口径回复。
- `llm_prompt`：已做敏感信息扫描和脱敏的通知润色 LLM 节点输入。
- `llm_prompt_redaction`：通知 Prompt 脱敏结果，只返回是否命中、处理动作和敏感类型，不返回原始敏感值。

## 10.1 POST /notice/review

用于对通知正文做正式发布前复核。该接口不重新生成通知，只校验正文是否保留事项、对象和截止时间，是否存在模板回退或敏感信息脱敏，以及是否已经由负责老师确认。

### 请求

```json
{
  "notice_text": "关于开展就业数据核查工作的通知...",
  "notice_metadata": {
    "topic": "就业数据核查",
    "audience": "各学院",
    "deadline": "6月20日"
  },
  "notice_template": {
    "id": "notice.check.v1",
    "fallback": false
  },
  "reviewer_confirmed": true
}
```

### 成功响应

```json
{
  "status": "success",
  "publication_approval": {
    "schema_version": "zhifutong.publication_approval.v1",
    "status": "approved",
    "publish_allowed": true,
    "reviewer_confirmed": true,
    "checks": [],
    "next_action": "可进入正式发布或平台回复环节。"
  }
}
```

审批状态：

- `approved`：全部校验通过且 `reviewer_confirmed=true`，可进入正式发布。
- `review_required`：没有阻断项，但仍缺人工确认或存在模板回退、敏感信息脱敏等需复核项。
- `blocked`：事项、对象、截止时间缺失或正文不一致，或简报审核失败；不得发布。

### 失败响应

当前实现对非法 JSON 会回退为空对象并生成默认通知。后续如果启用严格校验，建议返回：

```json
{
  "status": "error",
  "error_code": "REQUEST_INVALID_JSON",
  "message": "请求体不是合法 JSON。"
}
```

## 11. GET /files

列出可下载的公开输出文件。

### 请求

```http
GET /files
```

### 成功响应

```json
{
  "status": "success",
  "count": 2,
  "scope": "current_session",
  "historical_outputs_exposed": false,
  "files": [
    {
      "filename": "毕业去向正式统计_20260615_103000_ab12cd34.xlsx",
      "display_name": "统计表 Excel（2026-06-15 10:30）",
      "file_kind": "statistics_workbook",
      "file_kind_label": "统计表 Excel",
      "scope_summary": "本次会话文件",
      "size_kb": 42.5,
      "download_url": "http://127.0.0.1:8010/download/毕业去向正式统计_20260615_103000_ab12cd34.xlsx"
    },
    {
      "filename": "就业工作简报初稿_20260615_103000_ab12cd34.docx",
      "display_name": "就业简报 Word（2026-06-15 10:30）",
      "file_kind": "employment_brief",
      "file_kind_label": "就业简报 Word",
      "scope_summary": "本次会话文件",
      "size_kb": 18.2,
      "download_url": "http://127.0.0.1:8010/download/就业工作简报初稿_20260615_103000_ab12cd34.docx"
    }
  ]
}
```

### Dify 使用字段

- `files[].filename`：用于下载节点传参。
- `files[].display_name`：面向老师/评委的友好文件名，不替代真实下载文件名。
- `files[].file_kind` / `files[].file_kind_label`：生成物类型，例如 `statistics_workbook` / `统计表 Excel`、`employment_brief` / `就业简报 Word`。
- `files[].scope_summary`：当前用户可见该文件的授权范围摘要，例如本次会话、学院范围或资源范围。
- `files[].download_url`：用于直接返回给用户。
- `count`：判断本次会话是否已有可下载文件。
- `scope`：`current_session` 表示就业管理员查看当前会话文件，`resource_scope` 表示学院经办人按资源范围查看，`historical` 表示就业管理员显式开启历史输出。

### 安全默认

默认仅展示当前服务进程启动后生成且当前角色有权访问的文件。只有 `admin` 或 `employment_admin` 显式设置 `ZHIFUTONG_ALLOW_HISTORICAL_OUTPUTS=1` 时才允许展示历史输出。`college_operator` 必须带匹配的 `X-Zhifutong-Resource-Scope` 才能看到授权文件。

## 12. GET /download/{filename}

下载统计 Excel 或就业简报 DOCX。

### 请求

```http
GET /download/毕业去向正式统计_20260615_103000_ab12cd34.xlsx
```

### 成功响应

返回二进制文件流。

允许的公开输出类型：

- `.xlsx`
- `.docx`

### 失败响应

文件不存在或已清理：

```json
{
  "status": "error",
  "message": "文件不存在或已被清理。"
}
```

不允许下载：

```json
{
  "status": "error",
  "message": "只允许下载本次服务会话生成的文件。"
}
```

角色或资源范围不匹配：

```json
{
  "status": "error",
  "message": "当前角色无权访问该输出文件。"
}
```

非法路径或类型：

```json
{
  "status": "error",
  "message": "文件路径不合法。"
}
```

### Dify 使用字段

Dify 通常不需要解析该接口响应，只需把 `download_url` 作为最终链接返回给用户。`college_operator` 下载时必须带与文件元数据匹配的 `X-Zhifutong-Resource-Scope`。

## 13. Dify Workflow 字段建议

### 就业数据分析智能体

输入：

- `excel_file`

HTTP 输出变量：

- `total_count`
- `implemented_count`
- `unimplemented_count`
- `implementation_rate`
- `degree_summary`
- `top_unimplemented`
- `brief_text`
- `llm_brief_prompt`
- `download_url`
- `brief_download_url`
- `data_quality_score`
- `warnings`
- `abnormal_data`
- `quality_report_summary`
- `chart_data`
- `methodology_sheet`

LLM 节点约束：

- 只能使用上述数字。
- 数据质量、异常检测和图表说明只能使用 `warnings`、`abnormal_data`、`quality_report_summary` 和 `chart_data`。
- 不得虚构同比、历史趋势、招聘活动、学院访谈或政策变化。
- 若需要补充判断，使用“建议人工确认”。

### 咨询问答智能体

输入：

- `question`

HTTP 输出变量：

- `status`
- `answer`
- `sources`
- `llm_prompt`

分支：

- `status == "success"`：进入 LLM 润色或直接返回。
- `status == "not_found"`：转人工或提示补充知识库。
- `status == "error"`：提示用户补充问题。

### 通知公文智能体

输入：

- `topic`
- `audience`
- `deadline`

HTTP 输出变量：

- `notice_text`
- `llm_prompt`

LLM 节点约束：

- 不改变截止时间、通知对象和报送事项。
- 不补充未给出的电话、地点、附件名或联系人。
