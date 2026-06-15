# 智服通架构说明

本文档记录阶段 0 的系统边界和组件关系，供后续后端、Dify、RAG、数据智能和安全 worker 对齐。

## 1. 系统定位

智服通是面向高校学生服务中心的智能办公原型，当前以 FastAPI 服务为核心，围绕三类办公场景提供能力：

- 就业 Excel 统计：上传毕业去向 Excel，生成统计报表、未落实提醒和就业简报初稿。
- 咨询知识库问答：从 `咨询/` 目录内的业务资料检索参考答案，并生成可交给 LLM 严格润色的 Prompt。
- 简报与通知生成：依据统计结果或用户输入生成校内就业简报、通知初稿和 LLM 润色 Prompt。

阶段 0 的目标是固化当前原型的工程契约，让后续 worker 可以并行增强，而不破坏演示闭环。

## 2. 组件关系

```mermaid
flowchart LR
  user["工作人员 / Dify Workflow"] --> api["FastAPI 服务"]
  api --> excel["Excel 分析模块"]
  api --> consult["咨询知识库检索模块"]
  api --> notice["通知生成模块"]
  api --> brief["简报生成模块"]
  excel --> outputs["outputs 本地运行产物"]
  brief --> outputs
  consult --> kb["咨询/ DOCX 资料"]
  brief --> refs["简报/ 参考材料"]
  api --> llmPrompt["LLM Prompt 字段"]
  llmPrompt --> dify["Dify / LLM 节点"]
  dify --> user
```

### FastAPI

FastAPI 是当前唯一后端入口，负责：

- 暴露 `/api/status`、`/excel/analyze`、`/notice/generate`、`/consult/ask`、`/files`、`/download/{filename}` 等接口。
- 校验上传文件名、扩展名、大小和输出文件下载范围。
- 组装 Dify 易消费的 JSON 字段，包括统计字段、下载链接、简报文本、通知文本、咨询答案和 LLM Prompt。
- 返回统一的公开错误响应，默认不暴露 Python traceback。

### Excel 分析

Excel 分析模块读取 `.xlsx` 或 `.xls`，识别学院、学历、毕业去向等字段，生成：

- 多 Sheet 统计 Excel：最终汇总报表、学院学历去向统计、总体汇总、学历汇总、学院汇总、未落实提醒、脱敏明细含分类。
- 结构化统计 JSON：总人数、已落实人数、未落实人数、落实率、学历汇总、未落实 Top N 等。
- 就业简报初稿和 `llm_brief_prompt`。

阶段 0 保留当前“本地生成文件 + 返回下载链接”的模式；阶段 1 再增强数据质量、异常检测、图表和公式注入防护。

### 咨询知识库

咨询知识库当前读取 `excel_dify_project/咨询/` 下的 `.docx` 文件，按文本块进行关键词打分检索。

当前能力：

- 支持返回命中的来源文件名。
- 未命中时返回 `status=not_found`，并提示转人工核实。
- 返回 `llm_prompt`，要求 LLM 只依据检索资料回答，不编造流程、地点、电话或政策。

阶段 3 将升级为可评估 RAG，支持 PDF/DOCX 多格式解析、引用片段、命中章节和脱敏扫描。

### 简报 / 通知

简报模块基于 Excel 统计结果生成就业工作简报初稿，并输出 `llm_brief_prompt` 给 Dify 或 LLM 润色。

通知模块基于 `topic`、`audience`、`deadline` 生成正式通知初稿，并输出 `llm_prompt`。

阶段 2 将把 `简报/` 参考材料进一步模板化，形成“结构化数据 + 模板段落 + 可选 LLM 润色”的两段式流程。

### Dify / LLM

Dify 在当前架构中不直接处理原始 Excel 文件和本地输出治理，而是作为编排与文本增强层：

- 调用 FastAPI 获取结构化字段。
- 使用 `brief_text`、`notice_text`、`answer` 作为确定性初稿。
- 使用 `llm_brief_prompt`、`llm_prompt` 作为 LLM 节点输入。
- 将生成结果交由审核节点检查数字一致性、敏感信息和资料依据。

所有 LLM 节点必须遵守：

- 不改变 FastAPI 返回的统计数字。
- 不虚构政策、电话、地点、同比数据、招聘活动或领导活动。
- 对未命中的咨询问题明确提示人工核实。
- 不向外部模型发送姓名、学号、身份证号、手机号等可识别学生数据。

## 3. 数据流

### 就业数据分析

1. 用户或 Dify 以 `multipart/form-data` 上传就业 Excel。
2. FastAPI 校验文件扩展名和大小。
3. Excel 模块读取表格并生成统计结果。
4. 服务在 `outputs/` 下生成统计 Excel 和简报 DOCX。
5. 接口返回统计 JSON、文件下载链接、简报初稿和 LLM Prompt。
6. Dify 可将 Prompt 交给 LLM 润色，再由审核节点校验数字一致性。

### 咨询问答

1. 用户或 Dify 提交 `question`。
2. 咨询模块从本地知识资料检索相关片段。
3. 命中时返回答案、来源文件和 LLM Prompt。
4. 未命中时返回 `not_found`，并建议补充资料或转人工。
5. LLM 只能基于 `llm_prompt` 中的资料润色回答。

### 通知生成

1. 用户或 Dify 提交 `topic`、`audience`、`deadline`。
2. 通知模块生成确定性通知初稿。
3. 接口返回 `notice_text` 和 LLM 润色 Prompt。
4. LLM 润色时不得改变时间、对象和核心要求。

## 4. 本地文件边界

- `咨询/`：咨询知识资料，当前主要为 DOCX。
- `简报/`：就业简报参考材料。
- `outputs/`：运行时生成的 Excel 和 DOCX，默认不进入 Git。
- `.env`：本地配置文件，不应提交。
- `.env.example`：可提交的安全默认配置样例，不包含真实 secret。

## 5. 当前安全边界

阶段 0 已有的默认保护：

- 上传仅允许 `.xlsx`、`.xls`，默认最大 20 MB。
- `/files` 和 `/download/{filename}` 默认只暴露当前服务进程生成的文件。
- 只允许下载 `.xlsx` 和 `.docx` 类型的公开输出。
- 输出文件路径会被限制在 `outputs/` 内。
- 异常默认不返回 traceback。
- CORS 默认限制为本地演示地址。

阶段 0 尚未完全解决的风险：

- API token 保护已经可配置；公开演示或部署时必须设置 `ZHIFUTONG_API_TOKEN`。
- 输出文件 TTL 清理已经接入；历史 `outputs/` 仍需人工确认后迁移或清理。
- 原始明细默认不导出；如显式设置 `ZHIFUTONG_EXPORT_RAW_DETAIL=1`，仍需额外审批和脱敏复核。
- LLM 出口尚无统一脱敏扫描。
- RBAC、审计日志和更细的角色权限仍需在后续阶段完成。

这些风险的验收清单见 `docs/SECURITY_BASELINE.md`。
