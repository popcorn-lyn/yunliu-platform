# 智服通部署说明

本文档记录本地演示、Docker Compose 和公开部署前检查。所有公开部署都必须使用脱敏样例或经过授权的数据，并配置 `ZHIFUTONG_API_TOKEN` 和 `ZHIFUTONG_IDENTITY_CONTEXT_SECRET`。

## 1. 本地演示启动

Windows：

```bat
cd excel_dify_project
start.bat
```

macOS / Linux：

```bash
cd excel_dify_project
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
./start.sh
```

服务默认监听：

```text
http://127.0.0.1:8010
```

## 2. Docker Compose 部署

进入项目目录：

```bash
cd excel_dify_project
```

设置必要环境变量：

```bash
export ZHIFUTONG_API_TOKEN="replace-with-a-real-secret"
export ZHIFUTONG_IDENTITY_CONTEXT_SECRET="replace-with-a-real-32-char-plus-secret"
export ZHIFUTONG_ALLOWED_ORIGINS="https://your-demo-domain.example"
# 接入大工智能体平台时使用：
# export ZHIFUTONG_ALLOWED_ORIGINS="https://chat.dlut.edu.cn"
```

启动：

```bash
docker compose up --build
```

Compose 默认行为：

- 容器监听 `0.0.0.0:8010`，宿主机端口可用 `ZHIFUTONG_PORT` 调整。
- `outputs/` 和 `logs/` 使用 Docker named volume，避免运行产物进入 Git。
- 审计日志默认写入 `logs/audit.log`，保留 `ZHIFUTONG_AUDIT_RETENTION_DAYS=30` 天。
- Compose healthcheck 使用 `/readyz`，会检查脱敏样例、工作台构建及引用资源、输出目录和审计日志目录是否可用。
- 未设置 `ZHIFUTONG_API_TOKEN` 时 Compose 会拒绝启动。

## 3. 关键环境变量

| 变量 | 默认值 | 公开部署建议 |
| --- | --- | --- |
| `ZHIFUTONG_API_TOKEN` | 空 | 必须设置真实随机密钥 |
| `ZHIFUTONG_IDENTITY_CONTEXT_SECRET` | 空 | 平台/公开部署必须设置 32 字符以上随机密钥，用于验签平台或网关注入的角色、学院和资源范围 |
| `ZHIFUTONG_ALLOWED_ORIGINS` | 本地地址 | 改为明确 HTTPS origin；接入大工智能体平台时必须包含 `https://chat.dlut.edu.cn`，且不能带路径、query、fragment 或凭证 |
| `ZHIFUTONG_DEFAULT_ROLE` | `employment_admin` | 默认服务端角色；不要依赖公网请求自传角色 |
| `ZHIFUTONG_TRUST_PROXY_HEADERS` | `0` | 仅在可信代理剥离外部同名 header 并重新注入角色/范围时设为 `1` |
| `ZHIFUTONG_ALLOW_HISTORICAL_OUTPUTS` | `0` | 保持关闭 |
| `ZHIFUTONG_EXPORT_RAW_DETAIL` | `0` | 保持关闭，确需开启时走审批 |
| `ZHIFUTONG_OUTPUT_TTL_HOURS` | `24` | 按演示或部署要求设置短期留存 |
| `ZHIFUTONG_AUDIT_LOG_ENABLED` | `1` | 保持开启 |
| `ZHIFUTONG_AUDIT_RETENTION_DAYS` | `30` | 按学校或比赛要求设置 |

## 4. 上线前检查

- `.env` 不进入 Git，真实 token 只保存在本地或部署平台密钥管理。
- 公开发布前运行 `scripts/preflight_release.py --require-clean`，确认追踪文件不含本地配置、运行产物、私钥或明显 token。
- 公开发布前运行 `scripts/validate_env_template.py`，确认 `.env.example` 覆盖关键变量、安全默认值和空 secret 占位。
- 公开发布前运行 `scripts/audit_deployment_config.py --profile public --env-file <env-file>`，确认 token、CORS、debug、原始明细导出、历史输出、审计和代理 header 配置安全；接入大工智能体平台前改用 `--profile platform`，并确认 `ZHIFUTONG_ALLOWED_ORIGINS` 包含 `https://chat.dlut.edu.cn`。
- 平台接入身份或可信网关前运行 `scripts/validate_identity_gateway_contract.py`，确认 `docs/platform/identity_gateway_contract.json` 与后端角色、签名 header 和 TTL 限制一致。
- 公开环境必须设置 `ZHIFUTONG_API_TOKEN`。
- 公开或平台环境必须设置 `ZHIFUTONG_IDENTITY_CONTEXT_SECRET`；需要角色/范围切换时优先使用签名身份上下文，不让公网客户端直接自传角色。
- CORS 不使用 `*`，只允许干净的 HTTPS origin；接入大工智能体平台时必须包含 `https://chat.dlut.edu.cn`。
- `ZHIFUTONG_EXPORT_RAW_DETAIL=0`，默认不导出原始学生明细。
- `ZHIFUTONG_ALLOW_HISTORICAL_OUTPUTS=0`，默认不展示历史输出。
- `outputs/` 和 `logs/` 不挂载到公开静态目录。
- `/excel/analyze`、`/notice/generate`、`/consult/ask` 和 Prompt 处理端点在公开配置下必须要求 API token。
- `/audit/events` 只允许 `admin` 或 `auditor` 角色访问。
- 演示前先用脱敏样例跑通 `/healthz`、`/readyz`、`/api/status`、`/demo/status`、`/sample-data/employment.xlsx`、`/files`。
- 后端放到平台可访问的域名后，运行 `scripts/remote_platform_smoke.py` 验证远程插件链路、审计明细和审计汇总；公开地址应使用 HTTPS。

## 5. 验证命令

```bash
cd excel_dify_project
.venv/bin/python -m pytest
env PYTHONPYCACHEPREFIX=/private/tmp/zhifutong_pycache .venv/bin/python -m compileall main.py mainback.py zhifutong
node --check static/app.js
```

也可以直接运行项目统一检查脚本：

```bash
cd excel_dify_project
./scripts/preflight_release.py --require-clean
./scripts/validate_env_template.py
./scripts/validate_identity_gateway_contract.py
./scripts/audit_deployment_config.py --profile public --env-file .env --output /tmp/zhifutong_deployment_config_audit.json
./scripts/check.sh
```

如需生成平台或可信网关注入的签名身份 header，请先阅读 `docs/PLATFORM_IDENTITY_GATEWAY.md` 和 `docs/platform/identity_gateway_contract.json`，再在安全环境中设置身份上下文密钥，生成短期 header：

```bash
cd excel_dify_project
export ZHIFUTONG_IDENTITY_CONTEXT_SECRET="replace-with-a-real-32-char-plus-secret"
./scripts/sign_identity_context.py \
  --role college_operator \
  --college-scope 计算机学院 \
  --resource-scope college:computer:2026 \
  --subject staff-001 \
  --ttl-minutes 60
```

输出中的 `X-Zhifutong-Identity` 和 `X-Zhifutong-Identity-Signature` 可由平台网关注入到后端请求；脚本不会打印签名密钥。

GitHub Actions 的 `Zhifutong CI` 会调用同一脚本，避免本地和 CI 检查口径不一致。

后端已部署到平台可访问地址后，再额外运行：

```bash
cd excel_dify_project
export ZHIFUTONG_BACKEND_BASE_URL="<https-backend-url>"
./scripts/remote_platform_smoke.py \
  --base-url "$ZHIFUTONG_BACKEND_BASE_URL" \
  --token-env ZHIFUTONG_API_TOKEN \
  --identity-secret-env ZHIFUTONG_IDENTITY_CONTEXT_SECRET \
  --output /tmp/zhifutong_remote_smoke.json
```

上面的 `ZHIFUTONG_BACKEND_BASE_URL` 必须设置为真实 HTTPS 后端地址；占位 `base_url` 会被脚本、证据归档和最终打包拒绝。

该命令会上传内置脱敏样例并验证 `/api/status`、`/demo/status`、`/audit/events`、`/audit/summary`、`/excel/analyze`、`/notice/generate`、`/consult/ask`、`/files`、`/docs`、`/redoc`、`/openapi.json` 和实际生成文件 `/download/{filename}`；其中 `/api/status` 必须证明 API token 与签名身份上下文已启用、历史输出已隐藏、输出和审计留存配置有效且原始明细导出已关闭，三个插件、运维/接口文档入口以及生成文件下载入口无 token 访问必须返回 401/403，审计明细必须拒绝非审计身份且允许签名审计员读取脱敏明细，审计汇总必须拒绝非审计身份且允许签名审计员读取聚合统计。报告不会输出 API token、身份密钥、签名 header 或审计事件正文。

如果本机安装了 Docker，可额外执行：

```bash
cd excel_dify_project
ZHIFUTONG_API_TOKEN=replace-with-a-real-secret \
ZHIFUTONG_IDENTITY_CONTEXT_SECRET=replace-with-a-real-32-char-plus-secret \
docker compose config
```
