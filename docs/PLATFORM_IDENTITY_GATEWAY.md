# 智服通平台身份网关接入契约

本文用于把 `https://chat.dlut.edu.cn/`、学校统一身份系统或可信反向代理接入智服通后端。目标是让平台侧能安全注入角色、学院范围和资源范围，同时避免公网用户伪造权限 header。

机器可读契约见 `docs/platform/identity_gateway_contract.json`，并由 `excel_dify_project/scripts/validate_identity_gateway_contract.py` 校验。

## 1. 接入边界

后端公开或平台部署必须配置：

- `ZHIFUTONG_API_TOKEN`：平台插件/API 节点调用后端时使用，放在 `Authorization: Bearer <token>`。
- `ZHIFUTONG_IDENTITY_CONTEXT_SECRET`：平台或可信网关签发身份上下文时使用，只保存在平台 Secret 或部署环境变量中。
- `ZHIFUTONG_TRUST_PROXY_HEADERS=0`：公网默认保持关闭，优先使用签名身份上下文。

平台或网关必须先剥离外部请求自带的以下 header，再重新注入可信值：

- `X-Zhifutong-Identity`
- `X-Zhifutong-Identity-Signature`
- `X-Zhifutong-Role`
- `X-Zhifutong-College-Scope`
- `X-Zhifutong-Resource-Scope`

## 2. 签名身份上下文

平台侧生成 `X-Zhifutong-Identity`：

1. 组织 JSON payload，至少包含 `role` 和 `exp`。
2. 使用排序 key 和紧凑分隔符序列化 JSON。
3. 对 JSON 做 base64url 编码并去掉 padding。

平台侧生成 `X-Zhifutong-Identity-Signature`：

1. 对上一步 header 原文使用 `ZHIFUTONG_IDENTITY_CONTEXT_SECRET` 做 HMAC-SHA256。
2. 签名格式为 `sha256=<hex>`。

payload 字段：

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `role` | 是 | `admin`、`employment_admin`、`college_operator`、`consult_admin`、`auditor` |
| `exp` | 是 | Unix seconds 或 ISO 8601 UTC；最长 24 小时，公开演示建议 60 分钟内 |
| `sub` | 否 | 稳定内部用户 ID，不放手机号、邮箱、身份证号或真实姓名 |
| `college_scope` | 否 | 学院范围，字符串或数组，学院经办人必须提供 |
| `resource_scope` | 否 | 输出文件资源范围，学院经办人下载文件时必须匹配 |

## 3. 角色口径

| 角色 | 用途 | 范围要求 |
| --- | --- | --- |
| `admin` | 系统配置、全量就业分析、审计查询 | 不要求学院或资源范围 |
| `employment_admin` | 就业管理员，全量就业分析和统计输出下载 | 不要求学院或资源范围 |
| `college_operator` | 学院经办人，仅处理授权学院和资源范围 | 必须带 `college_scope` 和 `resource_scope` |
| `consult_admin` | 咨询知识维护和质量复核 | 不要求学院或资源范围 |
| `auditor` | 审计事件和审计摘要只读查询 | 不要求学院或资源范围 |

签名缺失、签名错误、过期、role 非法或服务端未配置密钥时，后端会返回 401 并写入 `auth.failed`，不会回退为默认角色。

## 4. 验收命令

```bash
cd excel_dify_project
./scripts/validate_identity_gateway_contract.py
./scripts/audit_deployment_config.py --profile platform --env-file .env --output /tmp/zhifutong_deployment_config_audit.platform.json
```

`platform` profile 要求 `ZHIFUTONG_ALLOWED_ORIGINS` 包含 `https://chat.dlut.edu.cn`，且每个 CORS origin 只能是 scheme、host 和可选端口，不能带路径、query、fragment 或凭证。

生成短期测试 header：

```bash
cd excel_dify_project
export ZHIFUTONG_IDENTITY_CONTEXT_SECRET="replace-with-a-real-32-char-plus-secret"
./scripts/sign_identity_context.py \
  --role college_operator \
  --college-scope 软件学院 \
  --resource-scope college:software:2026 \
  --subject staff-002 \
  --ttl-minutes 60
```

真实平台联调时，还需要用平台可访问的 HTTPS 后端运行 `remote_platform_smoke.py`，并把报告归档到 `platform_evidence/reports/remote_smoke.json`。
