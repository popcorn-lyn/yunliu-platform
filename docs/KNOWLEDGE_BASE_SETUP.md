# 智服通 · 大模型与知识库（RAG）接入清单

> 本文件汇总"接入 DeepSeek + 向量 RAG + 政策文件自动更新"所需的全部资料与配置。
> 你按 **F 节清单** 准备即可；密钥等敏感信息**只设环境变量 / 写本地 `.env`（已 gitignore），不要入库**。

---

## A. 大模型与 Embedding 密钥

| 用途 | 提供方（已定/可选） | 需要的东西 |
| --- | --- | --- |
| 对话 / 润色 / 咨询作答 | **DeepSeek**（已定） | API Key、base_url、模型名（deepseek-chat）|
| 文本向量化（Embedding）| **千问(推荐，中文更准)** 或 OpenAI | API Key、base_url、模型名 |

> 说明：DeepSeek 仅提供对话，不提供 embedding，所以向量化必须另用千问或 OpenAI。
> 推荐千问 `text-embedding-v3`（DashScope OpenAI 兼容端点），中文语料检索更准、国内可达。

---

## B. RAG 初始知识语料（咨询问答用）

### 现状体检（已实跑分块器）
- 当前 `咨询/` 共切出 **76 块**，来自 3 个 docx + 2 个 pdf 副本。
- **问题 1（重复）**：`值班常见问题(持续更新中).docx`(41块) 与 `值班常见问题.docx`(31块) 内容高度重复 → 建议只保留"持续更新中"最新版，删旧版与冗余 PDF。
- **问题 2（分块太粗）**：`2026届网上签约业务办理说明.docx`(1.5MB) 只切出 **4 块** → 需细化分块（按段落/长度、解析表格），否则网签类问题召回差。

### 建议补充的语料（可选，让答复更全）
- 三方协议 / 解约改签 / 档案转递 / 就业推荐表 办理指南
- 升学(保研/考研)、出国出境 去向登记说明
- 招聘会 / 宣讲会 安排与入场说明
- 各类**办事时限、地点、联系窗口**（咨询高频）

> 语料格式：docx / pdf / txt / md 均可；**结构化问答（Q：… A：…）或带小标题的最易切块、召回最准**。

---

## C. 政策文件自动更新（定期从官网 → 本地向量化）【新需求】

### 目标
定期从指定官网检查并下载**新政策文件**，自动解析→分块→向量化→并入本地知识库，使咨询问答始终基于最新政策。

### 运行方式
1. **可配置来源表** `docs/policy_sources.json`：每条含 `名称 / 列表页URL / 文件类型 / 是否启用 / 更新频率 / 访问要求 / 个人信息规则`。
2. **同步工具** `scripts/sync_policies.py`：默认 dry-run 生成可审计同步计划；显式加 `--fetch-list-pages` 后才抓列表页并提取 pdf/docx/html 等候选政策链接；再加 `--download` 才把候选文件按内容哈希去重暂存到 `excel_dify_project/policies/`（不直接入库）。
3. **人工复核**：暂存文件默认不进入咨询知识库；需确认来源、版本、文件内容和隐私规则后，再由知识库维护者上传到平台知识库或通过 `/consult/import` 导入本地调试库。
4. **增量向量化**：复核通过并入库后，现有 RAG 缓存会在语料变化后重建，按内容哈希跳过重复材料。
5. **定时**：生产可用 cron 跑 `sync_policies.py --sources ../docs/policy_sources.json --fetch-list-pages --download`；演示环境建议先跑 dry-run 报告，确认无异常后再下载。
6. **留痕**：同步计划写 JSON/Markdown 报告，下载时写 `policy_sync_manifest.json`，记录来源、URL、sha256、大小和人工复核状态。

### 合规与稳健（重要）
- 只抓**公开政策文件**；遵守 robots、限速、带 User-Agent，避免对官网造成压力。
- 每个官网结构不同 → 抓取规则**按来源单独配置**，你给网址我来适配。
- 抓取失败/格式异常不影响既有知识库（容错 + 回退）。
- 下载文件只进被 `.gitignore` 排除的 staging 目录；脚本不会覆盖既有咨询知识库资料，也不会把未复核材料自动上传到平台。

### 需要你提供
- **官网来源清单**：网址 + 大致说明（哪个栏目、什么类型文件）。我据此写每个来源的抓取规则。

### 提交流程与校验

1. 先查看机器可读知识库配置：`docs/platform/knowledge_base_manifest.json`。
2. 运行 `python scripts/validate_knowledge_base_manifest.py`，确认知识库目录、检索参数、证据映射和隐私要求与平台配置一致。
3. 查看已提供的 `docs/policy_sources.json` 初始来源；如需新增来源，可从 `docs/policy_sources.template.json` 复制条目。
4. 确认来源为真实官网栏目，必须使用 HTTPS 列表页 URL。
5. 只启用公开来源或已经授权的受控来源；不要抓需要个人账号登录、含真实学生个人信息或来源不明的页面。
6. 填写 `文件类型`、`更新频率`、`访问要求` 和 `个人信息规则`。
7. 提交前运行：

```bash
python scripts/validate_knowledge_base_manifest.py
python scripts/validate_policy_sources.py --sources ../docs/policy_sources.json
python scripts/sync_policies.py --sources ../docs/policy_sources.json --output /tmp/zhifutong_policy_sync_plan.json
```

如需实际检查官网候选链接，先确认来源清单无误，再运行：

```bash
python scripts/sync_policies.py \
  --sources ../docs/policy_sources.json \
  --fetch-list-pages \
  --download \
  --output /tmp/zhifutong_policy_sync_report.json \
  --markdown-output /tmp/zhifutong_policy_sync_report.md
```

`scripts/check.sh` 会校验知识库 manifest、模板和已存在的 `docs/policy_sources.json`，并运行 `sync_policies.py` dry-run，防止目录/检索参数与平台配置漂移，也防止把占位域名、HTTP URL、未授权来源或不受支持的文件类型带入知识库更新流程。

---

## D. 环境变量总表（写入 `.env`，已 gitignore）

```bash
# 大模型（DeepSeek）
ZHIFUTONG_LLM_API_KEY=
ZHIFUTONG_LLM_BASE_URL=https://api.deepseek.com
ZHIFUTONG_LLM_MODEL=deepseek-chat

# Embedding（千问 DashScope 兼容端点；或换 OpenAI）
ZHIFUTONG_EMBED_API_KEY=
ZHIFUTONG_EMBED_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
ZHIFUTONG_EMBED_MODEL=text-embedding-v3

# 开关：缺 key 时自动降级到确定性/关键词逻辑（演示不翻车）
ZHIFUTONG_LLM_ENABLED=1
ZHIFUTONG_RAG_ENABLED=1
```

## E. 新增依赖（我来装）
- `openai`（DeepSeek 与千问/OpenAI 均兼容此客户端）
- `numpy`（余弦相似度检索）
- `beautifulsoup4` + `httpx`（政策抓取与解析）

## F. 待你提供的清单 ✅（你照此给我即可）
- [ ] DeepSeek：API Key
- [ ] Embedding：选千问还是 OpenAI + 对应 API Key
- [ ] 初始补充语料（可选）：上述 B 节里你能提供的办事指南文档
- [ ] 是否同意：删除重复旧版值班 docx 与冗余 PDF、细化网签说明分块
- [ ] **官网政策来源清单**：网址 + 栏目/文件类型说明（用于自动更新）；填好后先运行 `scripts/validate_policy_sources.py --sources ../docs/policy_sources.json` 和 `scripts/sync_policies.py --sources ../docs/policy_sources.json --output /tmp/zhifutong_policy_sync_plan.json`

> 你给齐后：我让 Codex 做后端（LLM 客户端 / 向量 RAG / 政策抓取增量入库，全部带降级与脱敏护栏），我做前端（AI 润色稿 + 审核校验 + 带引用答案 + 知识库管理页），并全程把关验证。
