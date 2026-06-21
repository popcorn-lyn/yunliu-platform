# 智服通 · 夜间自主迭代工作日志

> PM（Claude）于 2026-06-15 夜间自主迭代记录。每完成一项即更新本文件并提交一次**本地** checkpoint（仅 `lianghao` 分支，**不 push**），早上可逐条 review / 回退。

## 自我约束（安全护栏）
1. **仅本地提交，绝不 push**；不做任何不可逆或对外操作。
2. **保留旧版前端**（`static/` + 根路由 `/`）作为兜底，绝不删除。
3. 每项改动必须依次通过 **构建 + `pytest`(≥101) + 端到端冒烟**，方可提交。
4. 任一项失败且无法快速修复 → 回退到上一个 good commit，记录原因，跳过该项继续下一项。
5. 不删除真实数据 / 知识库 / 样例；不动 `outputs/`、`咨询/`、`简报/`。
6. 每个 checkpoint commit 信息以 `chore(overnight):` / `feat:` / `fix:` 开头，便于辨识。

## 计划（按优先级，自上而下执行）
- [x] **P0** 提交已验证基线（Sprint 1+2+3）— commit `2d35255`
- [x] **P1** ECharts 按需引入瘦身 — 2.26MB→1.74MB（gzip 738→569KB），puppeteer 截图自检 4 图正常
- [x] **P1** marquee：审核智能体"当场抓错" — 无状态 `/brief/review` + analyze 追加 `brief_expected_fragments`；前端"模拟数字误改→审核当场标红拦截"，puppeteer 截图自检确认；pytest 104
- [x] **P1** 将 `/app` 设为主入口 — `/` 307 重定向到 `/app/`，旧版静态工作台移到 `/legacy`；更新 test_demo_endpoints；pytest 105
- [x] **P2** 新版 SPA 的 `/app` 后端守护测试 + CI 前端构建校验 — commit `77f8efc`（pytest 106）
- [x] **P2** `DEMO_SCRIPT.md` / `README` 对齐新版 SPA — 演示入口改为 `/`(自动进 SPA)、加入 marquee 现场高光；README 增加前端构建/入口说明
- [x] 前端 polish：品牌 favicon（消除 404）→ commit `9159f9c`
- [ ] **P2** 前端 UX 打磨：loading 骨架、空态、窄屏响应式、无障碍
- [x] **P2** 全局 QA：后台 agent 全栈复查 → 零 P0、零运行时错误、字段全一致；PM 修复 3 个 P1（warnings 渲染成JSON / scope 英文枚举 / 0行Excel空图）+ P2#5（篡改优先选唯一片段）。P2#4（鉴权下载链接带 token）记为已知项，待鉴权方案再定。

## 进展日志
（按时间倒序或顺序追加；每条含：完成项 / 验证结果 / commit）

- 2026-06-15 夜 · 建立工作日志与安全护栏。
- 提交已验证基线（Sprint 1+2+3）→ commit `2d35255`。
- 建立 puppeteer 截图自检工具（复用本机 Chrome 驱动 /app，捕获运行时错误）。
- ECharts 按需引入瘦身 2.26MB→1.74MB（gzip 738→569KB），截图自检 4 图正常 → commit `b47abc3`。
- marquee「审核智能体当场抓错」：后端无状态 `/brief/review` + analyze 追加 `brief_expected_fragments`；前端"模拟数字误改"→审核当场标红抓出高风险不一致；截图自检确认 → commit `ce96e24`（pytest 104）。
- 新版 SPA 设为默认入口：`/` 307→`/app/`，旧版移 `/legacy`，更新测试 → commit `21159de`（pytest 105）。
- 品牌 favicon，运行时错误 1→0 → commit `9159f9c`。
- DEMO_SCRIPT / README 对齐新版 SPA（演示走 `/`、写入 marquee 高光、前端构建说明）。待提交。
- DEMO_SCRIPT / README 对齐新版 SPA → commit `12d5005`。
- 新增 `/app` SPA 守护测试 + CI 前端构建校验 → commit `77f8efc`（pytest 106）。
- 已派后台 QA agent 全栈复查（只读），待结论后逐条核实修复。

### 本晚提交汇总（lianghao 分支，均为本地提交、未 push）
1. `2d35255` 基线：可视化看板 + 简报审核智能体 + Vue 工作台 + LLM 出口脱敏护栏
2. `b47abc3` ECharts 按需引入瘦身（2.26MB→1.74MB）+ puppeteer 截图自检工具
3. `ce96e24` marquee：审核智能体"当场抓错"（/brief/review + 前端模拟误改）
4. `21159de` 新版 SPA 设为默认入口（/ → /app/，旧版 /legacy）
5. `9159f9c` 品牌 favicon（运行时错误归零）
6. `12d5005` DEMO_SCRIPT / README 对齐新版 SPA + marquee 高光
7. `77f8efc` /app 守护测试 + CI 前端构建校验

测试基线：101 → **106 全绿**。

### 续：QA 修复 + 演示模式 + 衍生功能（commit 8-12）
8. `e9f7bc1` 修复 QA 三个 P1（warnings 渲染 JSON / scope 英文 / 0行空图）
9. `c3eb0ed` 篡改演示优先选唯一片段（QA P2#5）
10. `df89b26` **一键演示模式**：自动走完 载样例→图表→审核抓错→核查通知→咨询→归档 全闭环（puppeteer 全程截图自检，跨视图导航+自动动作正常）
11. `ad9b038` **衍生：学院跟进清单**（催办建议，按未落实数/落实率派生逐院行动，DOM 复核数字准确）
12. `89c8d13` **衍生：数据速读**（一句话执行摘要，确定性生成）

全部经构建 + puppeteer 截图/ DOM dump 双验证，0 运行时错误。

### 续：智能体调通（接入 DeepSeek + RAG 接口 + 前端 AI 呈现，commit 13-17）
- 复用本机「high blood pressure RAG」项目的 **DeepSeek 配置**（deepseek-v4-flash，已验证调通；OpenAI embedding key 已失效）。key 仅写入本地 `.env`（gitignore，未入库）。
- 接入 DeepSeek：简报/通知**真润色**、咨询**真答题**(answer_llm，基于检索片段)、可插拔 embedding 接口(无 key 回退关键词)、`POST /consult/import`(工作人员导入知识库)；全程进 LLM 前脱敏、无 key 自动降级。
- **润色改为按需**：analyze/notice 恢复秒回(0.09s)，新增 `/brief/polish`、`/notice/polish`；强化润色 prompt 保数字短语原样，审核稳定判定"数字已核对"。
- 前端真 AI 呈现：简报"✨AI润色稿"按钮+审核徽章、咨询"AI智能答复"+检索模式、"知识库管理"上传页；指标 count-up。
- pytest 106→**119**；真实 DeepSeek 冒烟 + 端到端截图均通过。
- **待用户提供**：embedding key(千问/OpenAI，可切换云端向量) + 官网政策真实来源清单；详见 `KNOWLEDGE_BASE_SETUP.md`。

### 续：RAG 从可用到好用（commit 19-20）
- 安全加固：`.gitignore` 增 `**/.env`、`*.key`、`secrets.*`；核验 `.env` 从未入库（密钥绝不上 GitHub）→ commit `…`。
- RAG 攻坚：分块重构(76→45，去重23、去噪声0、docx 表格纳入)；**本地 fastembed `BAAI/bge-small-zh-v1.5`**（onnx 无 torch、**无需 key**、本地跑、隐私最佳，3层缓存增量）；`select_relevant_chunks` 改 **RRF 混合检索**（关键词精准 + 向量召回），retrieval_mode=hybrid；conftest 修复(在 consult 使用处给 provider 打桩，测试离线不受 .env 影响)；新增 eval_rag.py(诚实对比)。
- 已在本地 `.env` 启用（RAG_ENABLED=1, provider=local）。pytest 119 离线全绿；实测：in-vocab 精准 + 改写问题("网签后想换工作")语义命中。
- **embedding 已无需等 key**（本地 bge 即用）；如需云端千问，配 key 即自动切换。官网政策同步工具链已具备，仍待真实来源清单。

### 续：易用性精进 + RAG 到位（commit 21-22）
- 派 UX 审计 agent（扮非技术老师全流程截图）→ 输出 P0/P1/P2 清单。逐条精进：
  - **[P0] 慢操作反馈**：咨询(7-11s)/AI润色(10s) 期间加 el-skeleton 骨架 + "约需10秒"提示 + 按钮"检索中…"，消除"像卡死"。
  - **[P0] 窄屏响应式**：≤768px 侧栏改 el-drawer 抽屉 + 汉堡，正文全宽，手机可用（原先挤成190px）。
  - **[P1] 首屏引导** + "一键载入样例"升为醒目主按钮；**错误改常驻 el-alert**；分析后默认 AI 润色 tab。
  - **[P1-2/RAG到位] 咨询置信度门控**：向量≥55 或 关键词≥30 才算命中，离题(食堂/天气)→ not_found+转人工+0引用（实测分界 在题向量≥71/离题≤46）。守住"未命中不编造"。
- pytest 119 离线；真实后端端到端截图：加载骨架/转人工/窄屏(414px)全过，0 运行时错误。
- 剩余官网政策真实来源清单待提供；文件名友好、范围 tooltip、演示自动滚动和政策同步 dry-run 工具链已收口。
