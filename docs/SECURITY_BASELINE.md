# 智服通安全基线

本文档记录阶段 0 的安全默认值、已知 P0 风险、历史 `outputs/` 本地治理提醒和后续安全验收清单。它不是“安全已经完成”的声明，而是后续 worker 并行改造时必须遵守的边界。

## 1. 数据分类

| 数据类型 | 示例 | 当前位置 | 风险等级 | 处理原则 |
| --- | --- | --- | --- | --- |
| 就业 Excel 原始数据 | 学院、学历、毕业去向、可能含姓名学号 | 用户上传、本地内存、输出 Excel 明细 Sheet | 高 | 默认本地处理，不进 Git，不发给外部 LLM |
| 统计汇总数据 | 学院人数、落实率、未落实人数 | API 响应、输出 Excel、简报 | 中 | 可用于 Dify，但不得反推出个人 |
| 咨询知识资料 | 网签、三方、档案、盖章流程 | `咨询/` | 中 | 回答需有依据，未命中转人工 |
| 简报参考材料 | 历史就业简报、格式样例 | `简报/` | 中 | 用于模板抽取，注意内部资料标识 |
| 运行产物 | 统计 Excel、简报 DOCX | `outputs/` | 高 | 默认不入 Git，需 TTL 清理和访问控制 |
| LLM Prompt | 简报润色、通知润色、咨询问答 Prompt | API 响应、Dify 节点 | 中到高 | 禁止携带可识别学生个人信息 |

## 2. 当前安全默认值

当前代码已具备的阶段 0 默认保护：

- `outputs/`、日志、政策来源 staging、缓存、虚拟环境等运行产物应通过 `.gitignore` 排除。
- 上传文件默认限制为 20 MB，可通过 `ZHIFUTONG_MAX_UPLOAD_MB` 调整。
- 上传文件扩展名仅允许 `.xlsx` 和 `.xls`。
- 配置 `ZHIFUTONG_API_TOKEN` 后，上传、文件列表、下载、接口文档和审计查询需要访问令牌。
- 配置 token 后，`/excel/analyze` 仅允许 `admin` 和 `employment_admin` 生成全量就业分析；`college_operator` 必须提供学院范围，且只统计授权学院行。
- `college_operator` 只能分析授权学院行，并只能查看或下载与 `X-Zhifutong-Resource-Scope` 匹配的当前会话文件。
- `/files` 默认只展示当前服务进程生成的公开输出文件。
- `/download/{filename}` 默认只允许下载当前服务进程生成的 `.xlsx` 和 `.docx` 文件。
- 输出文件默认按 `ZHIFUTONG_OUTPUT_TTL_HOURS=24` 在服务启动时清理过期公开产物。
- 统计 Excel 默认导出最小字段的 `脱敏明细_含分类`，不导出原始明细。
- 阶段 1 质量报告、异常检测和图表数据只能输出字段名、行号、问题类型、汇总指标和处理建议，不应包含姓名、学号、身份证号、手机号等可识别个人信息。
- 阶段 1 导出 Excel 前会防护公式注入：对用户来源文本中以 `=`、`+`、`-`、`@` 开头且可能被 Excel 解释为公式的单元格进行转义，并在质量报告中记录风险类型。
- 阶段 3 咨询问答进入外部 LLM 前必须执行脱敏扫描；命中手机号、学号、身份证号、邮箱等结构化个人标识时，默认只允许脱敏文本进入 Prompt，高风险场景可配置为阻断并提示转人工或删除个人信息后重试。
- 阶段 3 咨询引用字段 `sources_detail` / `citations` 只能包含来源文件、章节标题、命中片段、分数和 chunk 标识，不得携带原始学生个案信息。
- 下载路径会解析到 `outputs/` 内，避免路径穿越。
- 异常默认不返回 Python traceback；只有 `ZHIFUTONG_DEBUG_ERRORS=1` 时才返回调试信息。
- CORS 默认只允许 `http://127.0.0.1:8010` 和 `http://localhost:8010`。
- LLM Prompt 文案已要求不改变统计数字、不编造政策和流程。

阶段 6 已接入基础审计日志、演示级 RBAC、签名身份上下文、学院行级分析授权、文件级资源范围授权雏形、审计查询、审计摘要报表和审计日志留存清理，见 `docs/SECURITY_AUDIT.md`。当前代码会记录上传、下载、文件列表、鉴权失败、权限拒绝、审计查询、咨询和样例下载等安全事件；`docs/PLATFORM_IDENTITY_GATEWAY.md` 和 `docs/platform/identity_gateway_contract.json` 已给出平台身份网关接入契约，学校统一身份源、正式角色生命周期和更细粒度持久化授权策略仍待后续接入。

## 3. 必须保持的安全配置默认值

| 环境变量 | 安全默认值 | 说明 |
| --- | --- | --- |
| `ZHIFUTONG_MAX_UPLOAD_MB` | `20` | 限制单个 Excel 上传大小 |
| `ZHIFUTONG_DEBUG_ERRORS` | `0` | 生产和演示默认不暴露 traceback |
| `ZHIFUTONG_ALLOWED_ORIGINS` | `http://127.0.0.1:8010,http://localhost:8010` | 限制本地演示来源 |
| `ZHIFUTONG_ALLOW_HISTORICAL_OUTPUTS` | `0` | 默认不展示和下载历史运行产物 |
| `ZHIFUTONG_API_TOKEN` | 空 | 留空时保持本地演示兼容；配置后保护上传、下载、文件列表和接口文档 |
| `ZHIFUTONG_DEFAULT_ROLE` | `employment_admin` | 本地演示默认角色；公开部署应由可信后端或网关注入角色 |
| `ZHIFUTONG_IDENTITY_CONTEXT_SECRET` | 空 | 公开/平台部署应配置 32 字符以上随机密钥，用于验签平台或网关注入的角色、学院范围和资源范围 |
| `ZHIFUTONG_EXPORT_RAW_DETAIL` | `0` | 默认不导出原始明细，只导出最小字段脱敏明细 |
| `ZHIFUTONG_OUTPUT_TTL_HOURS` | `24` | 输出文件默认短期留存，服务启动时清理过期公开产物 |
| `ZHIFUTONG_LLM_REDACTION_ENABLED` | `1` | LLM Prompt 出口脱敏策略标记；当前代码安全默认扫描简报、通知和咨询 Prompt |
| `ZHIFUTONG_AUDIT_LOG_ENABLED` | `1` | 审计日志开关，日志不得含原始学生明细、咨询问题全文或个人敏感值 |
| `ZHIFUTONG_AUDIT_LOG_PATH` | `logs/audit.log` | JSONL 审计日志路径，默认位于 Git 忽略目录 |
| `ZHIFUTONG_AUDIT_RETENTION_DAYS` | `30` | 审计 JSONL 行默认保留 30 天，服务启动时清理过期行 |

阶段 0/1 当前代码已经消费上传限制、调试错误、CORS、历史输出、API token、原始明细导出、输出 TTL、质量报告和公式注入转义等能力；阶段 3 已覆盖咨询问答进入外部 LLM 前的脱敏扫描；阶段 6 已接入简报/通知 LLM Prompt 出口脱敏、发布审批闸门、基础 JSONL 审计日志、审计查询、审计摘要报表、审计留存清理、演示级 RBAC、签名身份上下文、学院行级分析授权和文件级资源范围授权雏形；学校统一身份源、正式角色生命周期和持久化资源授权策略仍是后续阶段工作。

## 4. P0 风险

以下风险在进入真实数据演示或部署前必须处理：

| 风险 | 当前状态 | 影响 | 建议修复阶段 |
| --- | --- | --- | --- |
| 公开演示未配置 API token | 已支持 `ZHIFUTONG_API_TOKEN`，但留空时兼容本地演示 | 公开环境若留空，敏感接口仍可被访问 | 阶段 0 已接入，部署前必须配置 |
| 原始明细显式导出 | 默认导出 `脱敏明细_含分类`；设置 `ZHIFUTONG_EXPORT_RAW_DETAIL=1` 后才导出原始明细 | 输出文件可能包含可识别学生数据 | 阶段 0 已缓解，后续补审批/RBAC |
| 输出文件长期留存 | 已支持 `ZHIFUTONG_OUTPUT_TTL_HOURS` 启动清理 | TTL 只能清理公开输出前缀，历史目录仍需人工治理 | 阶段 0 已接入，后续补审计 |
| 历史 `outputs/` 人工治理未完成 | 需人工确认 | 旧文件可能含真实学生数据 | 阶段 0 立即提醒 |
| LLM 出口夹带个人标识 | 咨询、简报和通知 Prompt 已统一经过脱敏扫描 | 后续若新增 LLM 节点，仍需沿用统一出口守卫 | 阶段 3/6 已部分缓解 |
| 咨询引用片段可能夹带个案信息 | 已对咨询引用片段和 Prompt 接入脱敏扫描 | 引用片段进入前端或 Dify 后可能泄露个人信息 | 阶段 3 已缓解 |
| 无 RBAC | 演示级 RBAC 和签名身份上下文已接入，`admin`/`auditor` 可查审计；`college_operator` 分析需匹配学院范围、下载需匹配资源范围 | 学院经办人、管理员、审计员已有基础区分，但仍需接入学校统一身份源和更完整的持久化授权策略 | 阶段 6 已部分缓解 |
| 无审计日志 | 基础 JSONL 审计、查询接口和 30 天留存清理已接入 | 可追踪上传、下载、文件列表访问、鉴权失败、权限拒绝、审计查询、咨询脱敏和过期清理 | 阶段 6 已缓解 |
| 文件内容未做深度校验 | 已在扩展名和大小后校验 `.xlsx` OpenXML 结构与 `.xls` OLE2 文件头 | 损坏文件或伪装文件会被明确拒绝；后续仍可增加表头模板和病毒扫描 | 阶段 1/6 已缓解 |
| Excel 公式注入 | 已在导出前统一转义，并在质量报告中记录风险类型 | 后续仍需覆盖更多文件内容校验场景 | 阶段 1 已缓解 |
| 质量报告泄露个人信息 | 报告默认只记录行号、字段、问题类型、处理建议，公式风险值隐藏 | 后续仍需更完整的数据分类和审批流程 | 阶段 1 已缓解 |

## 5. 历史 outputs 本地治理提醒

`excel_dify_project/outputs/` 是本地运行产物目录，可能包含历史统计 Excel、简报 DOCX 或调试文件。阶段 0 必须明确：

- 不自动删除历史文件，避免误删用户仍需要的本地材料。
- 仓库提交前确认 `outputs/` 不包含可识别学生数据。
- 发布前运行 `excel_dify_project/scripts/preflight_release.py --require-clean`，自动检查 Git 追踪文件中是否误纳入 `.env`、日志、运行产物、政策 staging、私钥或明显 token。
- 发布前运行 `excel_dify_project/scripts/validate_env_template.py`，自动检查 `.env.example` 关键变量、安全默认值和空 secret 占位。
- 公开部署前运行 `excel_dify_project/scripts/audit_deployment_config.py --profile public --env-file <env-file>`，自动检查 token、CORS、debug、原始明细导出、历史输出、审计和可信代理 header 配置。
- 默认交付包通过 `excel_dify_project/scripts/build_release_package.py` 生成，白名单见 `docs/release_manifest.json`；原始 `咨询/`、`简报/` 和 `0615.txt` 需人工确认授权与脱敏后才可另行提交。
- 历史文件需由项目负责人或数据管理员人工判断后迁移、归档或清理。
- 若必须保留历史文件，应移出 Git 工作区，放入受控本地目录或加密存储。
- 演示前建议清空或隔离历史 `outputs/`，只保留本次脱敏样例生成的文件。

建议人工治理步骤：

1. 暂停服务，避免生成新文件。
2. 检查 `excel_dify_project/outputs/` 内所有文件名和修改时间。
3. 对疑似真实数据文件进行业务确认。
4. 迁移需要保留的材料到受控目录。
5. 删除无保留价值的历史产物。
6. 重新启动服务并用脱敏样例生成演示文件。

## 6. LLM 和 Dify 安全要求

Dify/LLM 节点必须遵守：

- 不接收原始 Excel 明细行。
- 不接收姓名、学号、身份证号、手机号、邮箱、家庭住址等可识别学生个人信息。
- 简报和通知润色只能使用 FastAPI 返回的汇总数字和确定性初稿。
- 咨询问答只能基于知识库命中资料；未命中时转人工。
- 咨询问答成功响应必须包含 `sources_detail` 或 `citations`；引用只能展示来源文件、章节标题和必要片段。
- `retrieval_status=not_found`、`retrieval_status=partial` 或 `handoff_required=true` 时，不允许自动生成确定性答复，应转人工核实或提示补充资料。
- `redaction.contains_sensitive_data=true` 且 `redaction.action=blocked` 时，不允许调用外部 LLM。
- 脱敏结果只记录敏感类型和处理动作，不记录完整手机号、身份证号、学号、邮箱或家庭住址原文。
- LLM 输出不得新增未提供的电话、地点、政策、同比、排名解释或领导活动。
- 后续审核节点应检查数字一致性、敏感信息、虚构内容和来源引用。

阶段 3 咨询脱敏建议字段：

| 字段 | 说明 |
| --- | --- |
| `redaction.contains_sensitive_data` | 是否检测到个人敏感信息 |
| `redaction.action` | `none`、`redacted` 或 `blocked` |
| `redaction.redacted_fields` | 敏感类型列表，如 `phone`、`student_id`、`id_card`、`email` |
| `retrieval_status` | `hit`、`partial`、`not_found` 或 `blocked` |
| `handoff_required` | 是否需要人工核实或人工窗口处理 |

## 7. 后续安全验收清单

### 鉴权与权限

- [x] `/excel/analyze` 在配置 `ZHIFUTONG_API_TOKEN` 后需要认证。
- [x] `/notice/generate` 和 `/consult/ask` 在配置 `ZHIFUTONG_API_TOKEN` 后需要认证。
- [x] `/brief/review`、`/brief/polish` 和 `/notice/polish` 在配置 `ZHIFUTONG_API_TOKEN` 后需要认证。
- [x] `/files` 在配置 `ZHIFUTONG_API_TOKEN` 后需要认证。
- [x] `/download/{filename}` 在配置 `ZHIFUTONG_API_TOKEN` 后需要认证。
- [x] `/docs`、`/redoc`、`/openapi.json` 在配置 `ZHIFUTONG_API_TOKEN` 后需要认证。
- [x] 公开演示或部署环境必须配置 `ZHIFUTONG_API_TOKEN`，`audit_deployment_config.py --profile public` 会阻断缺失或占位 token。
- [x] 支持 `admin`、`employment_admin`、`college_operator`、`consult_admin`、`auditor` 等基础角色枚举。
- [x] 支持 `X-Zhifutong-Identity` + `X-Zhifutong-Identity-Signature` 签名身份上下文；公开/平台 profile 缺少 `ZHIFUTONG_IDENTITY_CONTEXT_SECRET` 会被部署审计阻断。
- [x] `/excel/analyze` 配置 token 后允许 `admin` 和 `employment_admin` 全量分析，允许 `college_operator` 仅分析授权学院行。
- [x] `/files` 和 `/download/{filename}` 对 `college_operator` 执行 `X-Zhifutong-Resource-Scope` 文件级范围匹配。
- [x] 输出文件资源范围元数据持久化到本地 registry，服务重启后可恢复文件级授权且不记录原始上传名或学生明细；已清理或缺失的输出文件会同步裁剪授权记录。
- [x] `/audit/events` 仅允许 `admin` 和 `auditor` 访问。
- [x] `/audit/summary` 仅允许 `admin` 和 `auditor` 访问。
- [ ] 学校统一身份源、正式角色生命周期、批次/审计范围等更完整的持久化资源授权策略仍待接入。

### 数据最小化

- [x] 默认不导出原始明细 Sheet。
- [x] 如需导出原始明细，必须显式开启 `ZHIFUTONG_EXPORT_RAW_DETAIL=1`。
- [x] 数据质量报告只记录行号、字段、问题类型、汇总指标和处理建议，不记录姓名、学号、身份证号、手机号等可识别个人信息。
- [x] 异常检测和图表数据只使用聚合结果，不返回原始学生行。
- [x] 明细导出前进行姓名、学号、手机号、身份证号等字段脱敏，默认导出的 `脱敏明细_含分类` 只包含最小字段。
- [x] API 响应默认只返回汇总数据和必要 Top N，不返回原始学生行，并用含敏感列的端到端测试防回归。

### Excel 导出安全

- [x] 导出 Excel 前对用户来源文本执行公式注入防护。
- [x] 以 `=`、`+`、`-`、`@` 开头的危险单元格按统一策略转义为文本。
- [x] 质量报告可记录公式注入风险码、字段、行号和处理动作，但不得记录完整敏感原文。
- [x] 统计口径说明、质量报告和图表数据 Sheet 不引入外部链接、宏、动态公式或可执行内容。

### 输出治理

- [x] `outputs/` 公开输出文件按 `ZHIFUTONG_OUTPUT_TTL_HOURS` 在服务启动时过期清理。
- [x] `/files` 不展示历史输出，除非显式开启；配置 token 后仍需鉴权。
- [x] 下载链接不能绕过已配置的 token 鉴权和文件级资源范围。
- [x] 输出文件名不包含用户上传文件原始敏感名称。

### LLM 安全

- [x] 当前简报、通知和咨询 Prompt 进入外部 LLM 前经过脱敏扫描。
- [x] 咨询问答进入外部 LLM 前经过脱敏扫描，命中手机号、学号、身份证号或邮箱时只输出脱敏文本。
- [x] 简报审核节点校验数字与 `/excel/analyze` 返回字段一致，`/brief/review` 和 `/brief/polish` 均有篡改数字回归测试。
- [x] `/brief/review`、`/brief/polish`、`/notice/generate` 和 `/notice/review` 返回 `publication_approval`，正式发布必须满足 `publish_allowed=true`。
- [x] 通知正文、元数据和通知 LLM Prompt 返回前都会脱敏；如发生脱敏或模板回退，发布审批闸门会要求人工复核。
- [x] 咨询回答必须带来源文件、章节标题和引用片段。
- [x] 咨询未命中必须返回 `retrieval_status=not_found`、空引用和 `handoff_required=true`。
- [x] 咨询引用片段经过敏感信息扫描，不向前端或 Dify 暴露原始学生个人信息。

### 日志与审计

- [x] 已补充阶段 6 审计日志文档基线和验收建议，见 `docs/SECURITY_AUDIT.md`。
- [x] 代码实现审计日志封装，默认由 `ZHIFUTONG_AUDIT_LOG_ENABLED=1` 开启。
- [x] 记录上传成功/失败、下载成功/拒绝、文件列表访问、鉴权失败、咨询问答、样例数据下载、过期输出清理等审计事件。
- [x] 每条请求审计日志记录事件类型、时间、请求路径、状态、`request_id` 和安全元数据。
- [x] 审计日志不记录原始 Excel 明细、咨询问题全文、手机号、身份证号、学号、邮箱、姓名或家庭住址等敏感值。
- [x] 文件名只记录安全摘要，不记录可能含姓名/学号的上传原名。
- [x] `/audit/events` 通过 token 和 `admin`/`auditor` 角色保护，审计员只能查看脱敏后的必要字段。
- [x] `/audit/summary` 通过 token 和 `admin`/`auditor` 角色保护，审计员只能查看聚合后的事件、状态、actor、role、path 和拒绝类计数。
- [x] 审计日志按 `ZHIFUTONG_AUDIT_RETENTION_DAYS` 清理过期 JSONL 行。
- [x] 每个请求有 `request_id`，并通过 `X-Request-ID` 响应头返回。
- [x] 生产默认关闭 debug traceback，并用单元测试覆盖默认不返回 `error_detail`。
- [x] 提供 `validate_env_template.py` 环境模板校验脚本，阻断 `.env.example` 缺关键变量、危险默认值或疑似真实密钥。
- [x] 提供 `audit_deployment_config.py` 部署配置审计脚本，公开 profile 会阻断空 token、占位 token、宽泛 CORS、debug、原始明细导出和历史输出暴露。

### 依赖与部署

- [x] Python 与前端直接依赖固定版本，并通过 `validate_dependency_pins.py` 纳入提交前门禁。
- [x] 已配置 Dependabot 跟踪 pip、npm 和 GitHub Actions 依赖更新，并在 PR 中使用 Dependency Review 阻断 high 及以上严重度的新增依赖风险。
- [x] 演示环境使用本地回环地址或受控内网，`.env.example` 校验会阻断非 localhost 模板来源。
- [x] 生产环境不得使用宽泛 CORS，公开 profile 审计会阻断 `*`、localhost 和非 HTTPS 来源。
- [x] `.env` 不进入 Git，真实 secret 只存本地或部署平台密钥管理；`.gitignore` 与 `preflight_release.py` 会阻断 `.env`、日志、运行产物和明显 secret 入库。
- [x] 已提供 `Dockerfile`、`docker-compose.yml`、`.dockerignore` 和 `start.sh`，支撑容器化部署和 macOS/Linux 一键启动。
- [x] Compose 启动要求设置 `ZHIFUTONG_API_TOKEN`，避免公开容器默认无鉴权。
- [x] 部署说明集中记录在 `docs/DEPLOYMENT.md`。
- [x] 已提供 GitHub Actions CI 和 `scripts/check.sh`，统一运行 pytest、compileall、前端 JS 语法、启动脚本语法和 Dify JSON 校验。

## 8. 安全验收结论模板

每个阶段结束时，安全 worker 应给出：

- 本阶段新增数据流。
- 是否触达学生个人信息。
- 是否进入外部 LLM。
- 新增接口的鉴权和权限状态。
- 输出文件和日志是否可清理。
- 剩余风险和阻塞项。
