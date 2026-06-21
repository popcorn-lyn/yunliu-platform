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
  excel --> quality["数据质量与异常检测"]
  quality --> chartData["图表数据 / 质量报告"]
  excel --> outputs["outputs 本地运行产物"]
  chartData --> outputs
  chartData --> api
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
- 暴露 `/demo/status` 和 `/sample-data/employment.xlsx`，支撑前端演示模式和脱敏样例一键载入。
- 挂载 `static/` 目录作为阶段 4 工作台资源；若静态首页不存在，则回退到旧版内嵌 HTML。
- 校验上传文件名、扩展名、大小和输出文件下载范围。
- 组装 Dify 易消费的 JSON 字段，包括统计字段、下载链接、简报文本、通知文本、咨询答案和 LLM Prompt。
- 返回统一的公开错误响应，默认不暴露 Python traceback。

### Excel 分析

Excel 分析模块读取 `.xlsx` 或 `.xls`，识别学院、学历、毕业去向等字段，生成：

- 多 Sheet 统计 Excel：最终汇总报表、学院学历去向统计、总体汇总、学历汇总、学院汇总、未落实提醒、脱敏明细含分类。
- 结构化统计 JSON：总人数、已落实人数、未落实人数、落实率、学历汇总、未落实 Top N 等。
- 就业简报初稿和 `llm_brief_prompt`。

阶段 0 保留当前“本地生成文件 + 返回下载链接”的模式；阶段 1 在兼容旧字段的前提下追加数据质量、异常检测、图表数据和公式注入防护。

阶段 1 增强链路：

- 字段识别：在读取表头后先做同义字段和表头变体识别，保留原字段名与标准字段名的映射，便于质量报告解释。
- 数据质量：检查必要字段缺失、空值比例、未知学院、未知学历、无法识别去向、疑似重复记录等问题，生成 `data_quality_score`、`warnings` 和质量报告 Sheet。
- 异常检测：基于学院、学历、去向等汇总结果识别学院落实率异常、未落实人数异常、学历口径不一致、去向分类未命中等问题，生成 `abnormal_data`。
- 图表数据：从同一份统计结果派生总体落实率、学院排名、学历分布、未落实 Top N 等 `chart_data`，并追加图表数据 Sheet。
- 口径说明：输出 `统计口径说明` Sheet，并在 API 中通过 `methodology_sheet` 告知 Dify 或前端可引用的口径位置。
- 兼容输出：新增 Sheet 只追加在既有 Sheet 后，新增 JSON 字段只追加在成功响应中，不改动阶段 0 字段名和统计含义。

### 咨询知识库

咨询知识库当前读取 `excel_dify_project/咨询/` 下的 `.docx` 文件，按文本块进行关键词打分检索。

当前能力：

- 支持返回命中的来源文件名。
- 未命中时返回 `status=not_found`，并提示转人工核实。
- 返回 `llm_prompt`，要求 LLM 只依据检索资料回答，不编造流程、地点、电话或政策。

阶段 3 将升级为可评估 RAG，支持 PDF/DOCX 多格式解析、引用片段、命中章节和脱敏扫描。

阶段 3 目标链路：

- 资料解析：支持 DOCX、PDF、TXT/Markdown，多格式统一抽取为带来源元数据的文本块。
- 结构化分块：优先按标题、问答条目、流程步骤和表格语义分块，保留 `source_file`、`section_title`、`chunk_id` 和 `snippet`。
- 检索与引用：接口返回 `retrieval_status`、`sources_detail` 或 `citations`；每条成功回答至少给出来源文件和命中片段。
- 低命中兜底：资料未命中时返回 `retrieval_status=not_found` 和 `handoff_required=true`，Dify 必须转人工或提示补充知识库。
- 脱敏出口：咨询问题、命中片段和 `llm_prompt` 进入外部 LLM 前经过敏感信息扫描；命中手机号、学号、身份证号、邮箱等结构化标识时默认输出脱敏文本，高风险场景可配置为阻断。

### 简报 / 通知

简报模块基于 Excel 统计结果生成就业工作简报初稿，并输出已脱敏扫描的 `llm_brief_prompt` 给 Dify 或 LLM 润色。

阶段 2 已将简报生成升级为“结构化数据 + 模板段落 + 质量检查 + 可选 LLM 润色”的两段式流程：

- `brief_sections` 保存简报头、编者按、进展情况、工作建议、报送范围与附件等结构化段落。
- `brief_quality_checks` 校验关键数字是否来自统计结果、是否出现无依据同比表述、是否遗漏附件说明。
- `brief_data_sources` 记录简报使用的统计来源，便于 Dify 审核节点追溯。

通知模块基于 `topic`、`audience`、`deadline` 和 `notice_type` 生成正式材料初稿，并输出已脱敏扫描的 `llm_prompt`。阶段 2 已支持 `催报通知`、`会议通知`、`核查通知`、`情况通报`、`工作总结` 五类模板。

Prompt 文案集中在 `zhifutong/prompt_templates.py`，避免简报和通知润色要求散落在路由函数中。

### Dify / LLM

Dify 在当前架构中不直接处理原始 Excel 文件和本地输出治理，而是作为编排与文本增强层：

- 调用 FastAPI 获取结构化字段。
- 使用 `brief_text`、`notice_text`、`answer` 作为确定性初稿。
- 使用 `llm_brief_prompt`、`llm_prompt` 作为 LLM 节点输入，并使用对应 redaction 字段判断是否提示“已脱敏处理”。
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
4. 阶段 1 质量模块基于原始读取结果和标准化字段生成质量报告、异常检测和图表数据。
5. 服务在 `outputs/` 下生成统计 Excel 和简报 DOCX；统计 Excel 在旧 Sheet 后追加口径说明、质量报告和图表数据。
6. 接口返回统计 JSON、阶段 1 追加字段、文件下载链接、结构化简报段落、简报质量检查和 LLM Prompt。
7. Dify 可将 Prompt 交给 LLM 润色，再由审核节点校验数字一致性、数据质量风险和敏感信息。

### 咨询问答

1. 用户或 Dify 提交 `question`。
2. 安全层先扫描问题中的可识别个人信息；若命中敏感信息，先脱敏后再进入检索和 LLM Prompt，高风险场景可返回 `blocked`。
3. 咨询模块从本地知识资料或可替换检索服务中检索相关片段。
4. 命中时返回答案、`retrieval_status=hit`、来源文件、章节标题、命中片段和 LLM Prompt。
5. 部分命中时返回 `retrieval_status=partial`，前端或 Dify 应提示人工复核。
6. 未命中时返回 `retrieval_status=not_found`、空引用和 `handoff_required=true`，并建议补充资料或转人工。
7. LLM 只能基于脱敏后的 `llm_prompt` 中的资料润色回答。

### 通知生成

1. 用户或 Dify 提交 `topic`、`audience`、`deadline`。
2. 通知模块生成确定性通知初稿。
3. 接口返回 `notice_text` 和 LLM 润色 Prompt。
4. LLM 润色时不得改变时间、对象和核心要求。

## 4. 本地文件边界

- `咨询/`：咨询知识资料，当前主要为 DOCX。
- `简报/`：就业简报参考材料。
- `static/`：阶段 4 静态工作台资源，用于演示模式、样例载入和结果预览。
- `sample_data/`：脱敏合成样例 Excel、预期统计结果和咨询评测集。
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

当前仍需继续治理的风险：

- API token 保护已经可配置；公开演示或部署时必须设置 `ZHIFUTONG_API_TOKEN`。
- 输出文件 TTL 清理已经接入；历史 `outputs/` 仍需人工确认后迁移或清理。
- 原始明细默认不导出；如显式设置 `ZHIFUTONG_EXPORT_RAW_DETAIL=1`，仍需额外审批和脱敏复核。
- 简报、通知和咨询 Prompt 出口已做统一脱敏扫描；后续新增 LLM 节点需要继续复用同一出口守卫。
- 基础审计日志、`/audit/events` 查询、审计留存清理、演示级 RBAC、签名身份上下文、学院/文件资源范围授权和审计报表已接入；学校统一身份源、正式角色生命周期和更细粒度资源授权仍需在后续阶段完成。

这些风险的验收清单见 `docs/SECURITY_BASELINE.md`。
