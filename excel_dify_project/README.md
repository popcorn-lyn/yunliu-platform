# 智服通 - 学生服务中心智能办公系统

本项目面向学生服务中心办公场景，提供就业数据分析、就业简报生成、通知生成和学生咨询问答能力。

## 已实现功能

- 上传就业 Excel，自动识别学院、学历、毕业去向等字段。
- 生成毕业去向正式统计表，包含多 Sheet 汇总结果。
- 按 `简报` 文件夹中的常见就业简报风格生成就业工作简报 Word 初稿。
- 根据统计结果生成可交给大模型润色的提示词。
- 根据输入事项生成正式通知初稿。
- 从 `咨询` 文件夹中的资料检索学生常见问题答案，并返回来源引用和脱敏状态。
- 提供脱敏样例数据下载和演示模式状态接口，方便比赛现场一键走完整流程。

## 运行方式

依赖已经设计为安装在项目本地 `.venv` 虚拟环境中，不需要安装到全局 Python。

1. 如需重新创建本地环境：

```bash
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

2. 启动服务：

```bash
.venv\Scripts\python.exe -m uvicorn main:app --reload --host 127.0.0.1 --port 8010
```

也可以在 Windows 上直接运行：

```bash
start.bat
```

macOS / Linux 可运行：

```bash
./start.sh
```

3. 打开浏览器访问：

```text
http://127.0.0.1:8010
```

## 首次安装依赖

```bash
pip install -r requirements.txt
```

如果希望严格只安装到项目本地环境，请使用：

```bash
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 演示流程

1. 进入首页工作台，或访问 `/demo/status` 查看演示步骤。
2. 使用“一键载入脱敏样例数据”，或手动上传就业数据 Excel。
3. 查看统计指标、数据质量提醒、异常检测、图表数据和就业简报初稿。
4. 下载统计表和就业简报 Word，并查看大模型润色提示词。
5. 进入“通知生成”，输入事项、对象、截止时间和通知类型并生成通知。
 6. 进入“学生咨询问答”，输入网签、三方、档案、解约等问题查看参考答案、来源引用和未命中转人工提示。

可直接下载脱敏样例：

```text
http://127.0.0.1:8010/sample-data/employment.xlsx
```

## 后续可接大模型的位置

- 就业简报润色：使用上传接口返回的 `llm_brief_prompt`。
- 通知润色：使用 `/notice/generate` 返回的 `llm_prompt`。
- 学生咨询问答：使用 `/consult/ask` 返回的 `llm_prompt`，并要求模型只依据检索资料回答。

## 工程结构

```text
excel_dify_project/
  main.py                 # 兼容入口，保留 uvicorn main:app
  zhifutong/
    app.py                # FastAPI 路由与应用装配
    config.py             # 路径、跨域、上传限制等配置
    security.py           # 上传校验、下载白名单、错误响应
    employment.py         # Excel 字段标准化与就业统计
    briefs.py             # 就业简报初稿与大模型提示词
    consult.py            # 咨询资料检索
    documents.py          # docx 读取与简单 docx 生成
    notice.py             # 通知初稿生成
    templates.py          # 旧版演示首页 HTML 兜底
  static/                 # 阶段 4 静态工作台资源
  sample_data/            # 脱敏样例数据与评测集
  咨询/                   # 咨询知识资料
  简报/                   # 简报参考材料
  outputs/                # 本地运行产物，默认不进入 Git
  logs/                   # 本地审计日志，默认不进入 Git
  Dockerfile              # 容器部署入口
  docker-compose.yml      # 本地或演示环境 Compose 配置
  start.sh                # macOS/Linux 一键启动脚本
  scripts/check.sh        # 本地与 CI 共用质量检查脚本
```

## 前端工作台（新版 Vue SPA）

新版工作台位于 `frontend/`（Vue 3 + Vite + Element Plus + ECharts），构建产物 `frontend/dist/` 由 FastAPI 挂载在 `/app`；根路径 `/` 在构建产物存在时自动重定向到 `/app`。旧版纯静态工作台保留在 `/legacy` 作为兜底。

```bash
cd frontend
npm install      # 首次安装依赖
npm run dev      # 开发：http://localhost:5173，自动把 /excel、/notice 等接口代理到 127.0.0.1:8010
npm run build    # 构建到 frontend/dist（已纳入版本库，演示机无需安装 node 即可由后端直接服务）
```

- `frontend/dist/` 已提交，`git clone` 后仅需安装 Python 依赖并启动 FastAPI，即可在 `/app` 看到新版工作台。
- 修改前端源码后，需重新 `npm run build` 生成 `dist`，再运行 `./scripts/validate_frontend_dist.py` 确认构建产物引用完整并随提交入库。
- `frontend/scripts/shoot.mjs` 为前端可视化自检工具（复用本机 Chrome 截图）。

## 部署

部署说明见 `../docs/DEPLOYMENT.md`。公开部署必须设置 `ZHIFUTONG_API_TOKEN`，并将 `ZHIFUTONG_ALLOWED_ORIGINS` 改为明确域名。提交或发包前可运行 `./scripts/validate_env_template.py` 检查 `.env.example`，真实环境上线前再运行 `./scripts/audit_deployment_config.py --profile public --env-file .env`。

## 安全与隐私默认值

- `outputs/`、日志、缓存和虚拟环境已加入 `.gitignore`，避免把运行产物和可能含学生数据的文件提交到仓库。
- `.env.example` 通过 `scripts/validate_env_template.py` 校验，要求关键变量完整、危险开关安全默认、密钥字段为空或明显占位。
- `ZHIFUTONG_API_TOKEN` 留空时保持本地演示兼容；配置后会保护平台插件接口、Prompt 处理接口、上传、文件列表、下载和接口文档。
- 基础 RBAC 已接入，`admin` 和 `auditor` 可以访问 `/audit/events`；公开部署时必须配置 API token，并由可信网关或后端设置角色。启用 API token 后，默认不信任客户端自传角色/范围 header；只有设置 `ZHIFUTONG_TRUST_PROXY_HEADERS=1` 时才接受可信代理注入的角色和范围。
- `/files` 默认只展示当前服务进程启动后生成的文件，不展示历史输出。
- `/download/{filename}` 默认只允许下载当前服务进程生成的 `.xlsx` 和 `.docx` 文件。
- `/sample-data/employment.xlsx` 只提供仓库内置脱敏合成样例，不用于真实学生数据分发。
- 输出文件默认按 `ZHIFUTONG_OUTPUT_TTL_HOURS=24` 在服务启动时清理过期公开产物。
- 审计日志默认写入 `logs/audit.log`，记录上传、咨询、下载、文件列表、认证失败、权限拒绝、审计查询和过期清理事件；文件名使用短哈希，不记录原始学生明细、咨询问题全文或 token。
- 审计日志默认保留 30 天，服务启动时只清理过期 JSONL 行，不删除业务输出文件。
- 客户端可传 `X-Request-ID`，服务端会在响应头返回相同 ID，便于串联 Dify 工作流和审计日志。
- 统计 Excel 默认不导出原始明细，只导出最小字段的脱敏明细。
- 咨询问答进入外部 LLM Prompt 前会对手机号、学号、身份证号、邮箱等结构化敏感信息脱敏。
- 上传文件默认限制为 20 MB，只接受 `.xlsx` 和 `.xls`。
- 接口异常默认不返回 Python traceback；如需本地调试，可设置 `ZHIFUTONG_DEBUG_ERRORS=1`。
- CORS 默认只允许 `http://127.0.0.1:8010` 和 `http://localhost:8010`。

可选环境变量：

```bash
ZHIFUTONG_MAX_UPLOAD_MB=20
ZHIFUTONG_DEBUG_ERRORS=0
ZHIFUTONG_ALLOWED_ORIGINS=http://127.0.0.1:8010,http://localhost:8010
ZHIFUTONG_ALLOW_HISTORICAL_OUTPUTS=0
ZHIFUTONG_API_TOKEN=
ZHIFUTONG_DEFAULT_ROLE=employment_admin
ZHIFUTONG_TRUST_PROXY_HEADERS=0
ZHIFUTONG_OUTPUT_TTL_HOURS=24
ZHIFUTONG_EXPORT_RAW_DETAIL=0
ZHIFUTONG_AUDIT_LOG_ENABLED=1
ZHIFUTONG_AUDIT_LOG_PATH=logs/audit.log
ZHIFUTONG_AUDIT_RETENTION_DAYS=30
```

## 测试

```bash
pip install -r requirements-dev.txt
python -m pytest
```

推荐在提交前运行完整质量门禁：

```bash
./scripts/check.sh
```

GitHub Actions 会在 `main` 和 `lianghao` 分支 push 以及 PR 中运行同一套检查。
