# 智服通平台配置操作清单

本文用于在 `https://chat.dlut.edu.cn/` 上实际配置“智服通学生服务中心智能体”。它是 `docs/PLATFORM_AGENT_BUILD_GUIDE.md` 的落地版，目标是让团队成员可以逐项照着做、截图留证、最后完成平台端到端演示。

## 0. 配置前准备

- [ ] 确认平台账号可以进入智能体搭建页面。
- [ ] 确认本团队成员名单，参赛期间模块权限只开放给团队成员。
- [ ] 准备平台可访问的真实 HTTPS 后端 API 地址，并在运行证据初始化和远程冒烟前导出为 `ZHIFUTONG_BACKEND_BASE_URL`；该地址后续必须写入 `agent.backend_base_url`，并与远程冒烟报告 `base_url` 一致。
- [ ] 准备 API token，真实 token 不写入仓库、不写入截图。
- [ ] 确认是否接入平台/学校身份网关；如需按角色、学院或资源范围授权，先阅读 `docs/PLATFORM_IDENTITY_GATEWAY.md` 并校验 `docs/platform/identity_gateway_contract.json`。
- [ ] 准备脱敏就业 Excel 样例。
- [ ] 准备知识库资料，确认不含真实学生个人信息。
- [ ] 按 `docs/platform/knowledge_base_manifest.json` 核对知识库目录、检索参数、资料治理规则和截图证据。
- [ ] 准备演示问题和推荐问题。

## 1. 新建智能体

| 配置项 | 建议值 |
| --- | --- |
| 智能体名称 | 智服通学生服务中心智能体 |
| 智能体描述 | 面向学生服务中心的就业统计、材料生成、政策咨询和人工复核助手 |
| 目标用户 | 学生服务中心老师、学院就业经办人、学生咨询用户 |
| 主要能力 | 就业数据分析、简报通知生成、知识库咨询问答、敏感信息提醒 |
| 发布范围 | 参赛期间仅团队成员 |

开场白建议：

```text
你好，我是智服通学生服务中心智能体。你可以上传脱敏就业 Excel 生成统计摘要和质量提醒，也可以让我生成学院核查通知，或咨询三方协议、推荐表、档案派遣等就业手续。我会优先依据知识库和后端统计结果回答，资料未命中或涉及敏感信息时会提示人工复核。
```

## 2. 推荐问题

建议配置 6 个推荐问题：

- [ ] 上传一份就业 Excel，帮我生成就业统计摘要。
- [ ] 根据当前就业数据生成一份学院核查通知。
- [ ] 帮我写一份催报 2026 届就业进展数据的通知。
- [ ] 学生三方协议遗失后应该怎么办？
- [ ] 推荐表如何补办，需要哪些材料？
- [ ] 这份就业数据有哪些质量风险？

## 3. 知识库配置

建议新建知识库：`智服通知识库`。

目录结构：

```text
智服通知识库/
  01_就业手续/
  02_学生服务中心FAQ/
  03_材料模板/
  04_演示样例/
```

上传资料前检查：

- [ ] 文件标题、章节、发布日期清楚。
- [ ] 旧版本和新版本没有混放。
- [ ] 办事指南写清条件、材料、入口和时限。
- [ ] FAQ 是一问一答，口径统一。
- [ ] 表格模板只包含字段说明、填写规则和常见错误。
- [ ] 删除真实姓名、学号、身份证号、手机号、邮箱等个人信息。
- [ ] 删除涉密、敏感或非公开材料。

建议知识库检索参数：

| 参数 | 建议值 | 说明 |
| --- | --- | --- |
| `query` | 用户当前问题 | 来自开始节点或意图识别节点 |
| `kb_names` | 智服通知识库 | 避免一次绑定过多无关知识库 |
| `top_k` | 5 | 初步召回候选片段 |
| `top_show` | 3 | 传给后续节点的片段数量 |
| `min_reranked` | 中等偏高 | 低相关内容进入转人工 |

## 4. 插件/API 配置

插件字段以 `docs/PLATFORM_PLUGIN_SPEC.md`、`docs/platform/plugin_manifest.json` 和 `docs/platform/openapi.json` 为准；若平台支持 OpenAPI 导入，可先导入 `docs/platform/openapi.json`，再把 `baseUrl` 替换为平台插件实际调用的 `agent.backend_base_url`，并按清单核对变量名、分支和安全约束。平台配置时不要手工改字段名，避免工作流变量和后端响应脱节。

### 4.1 就业数据分析插件

| 配置项 | 建议值 |
| --- | --- |
| 插件名称 | 就业数据分析插件 |
| 方法 | `POST` |
| 路径 | `/excel/analyze` |
| 请求类型 | `multipart/form-data` |
| 认证 | `Authorization: Bearer {{API_TOKEN}}` |

输入参数：

| 参数 | 类型 | 来源 | 必填 |
| --- | --- | --- | --- |
| `excel_file` | file | 上传文件节点 | 是 |
| `college_scope` | string | 学院经办人场景 | 否 |

输出映射：

| 后端字段 | 平台变量 |
| --- | --- |
| `total_count` | `total_count` |
| `implemented_count` | `implemented_count` |
| `unimplemented_count` | `unimplemented_count` |
| `implementation_rate` | `implementation_rate` |
| `data_quality_score` | `data_quality_score` |
| `warnings` | `quality_warnings` |
| `abnormal_data` | `abnormal_data` |
| `brief_text` | `brief_text` |
| `brief_quality_checks` | `brief_quality_checks` |
| `download_url` | `statistics_download_url` |
| `brief_download_url` | `brief_download_url` |

### 4.2 通知生成插件

| 配置项 | 建议值 |
| --- | --- |
| 插件名称 | 通知生成插件 |
| 方法 | `POST` |
| 路径 | `/notice/generate` |
| 请求类型 | `application/json` |

输入参数：

| 参数 | 类型 | 来源 | 默认值 |
| --- | --- | --- | --- |
| `topic` | string | 用户输入或代码块提取 | 报送2026届毕业生就业进展数据 |
| `audience` | string | 用户输入或默认 | 各学部、学院 |
| `deadline` | string | 用户输入 | 需人工确认 |
| `notice_type` | string | 选择器或用户输入 | 核查通知 |

输出映射：

| 后端字段 | 平台变量 |
| --- | --- |
| `notice_text` | `notice_text` |
| `notice_type` | `notice_type_resolved` |
| `notice_template` | `notice_template` |
| `notice_metadata` | `notice_metadata` |
| `notice_redaction` | `notice_redaction` |
| `publication_approval` | `notice_publication_approval` |
| `llm_prompt` | `notice_llm_prompt` |
| `llm_prompt_redaction` | `notice_prompt_redaction` |

### 4.3 咨询问答插件

| 配置项 | 建议值 |
| --- | --- |
| 插件名称 | 咨询问答插件 |
| 方法 | `POST` |
| 路径 | `/consult/ask` |
| 请求类型 | `application/json` |

输入参数：

| 参数 | 类型 | 来源 | 必填 |
| --- | --- | --- | --- |
| `question` | string | 用户当前问题 | 是 |

输出映射：

| 后端字段 | 平台变量 |
| --- | --- |
| `answer` | `consult_answer` |
| `retrieval_status` | `retrieval_status` |
| `sources_detail` | `sources_detail` |
| `citations` | `citations` |
| `handoff_required` | `handoff_required` |
| `redaction` | `redaction` |
| `llm_prompt` | `consult_llm_prompt` |

## 5. 工作流配置

### 5.1 总入口

节点顺序：

```text
开始节点
  -> 意图判断节点
  -> 选择器
    -> 就业数据分析分支
    -> 通知生成分支
    -> 咨询问答分支
    -> 人工复核/兜底分支
```

意图判断提示词要点：

```text
请判断用户当前意图，只输出 JSON。
可选 intent:
- employment_analysis: 用户上传 Excel 或要求统计就业数据
- notice_generation: 用户要求生成通知、催报、核查、会议、总结
- consult_qa: 用户咨询就业手续、政策、材料、流程
- handoff: 资料不足、含敏感信息、请求超出范围
不要回答业务问题，只做意图分类。
```

### 5.2 就业数据分析分支

节点：

- [ ] 上传文件节点。
- [ ] 就业数据分析插件。
- [ ] 代码块：提取核心指标和质量风险。
- [ ] 选择器：判断质量分和异常数据。
- [ ] 大模型：生成统计摘要。
- [ ] 结束节点：展示摘要、质量提醒和下载链接。

分支条件：

| 条件 | 动作 |
| --- | --- |
| `data_quality_score < 80` | 提示人工复核 |
| `abnormal_data` 非空 | 展示异常清单 |
| 插件调用失败 | 提示检查文件格式或稍后重试 |

### 5.3 通知生成分支

节点：

- [ ] 参数收集节点。
- [ ] 通知生成插件。
- [ ] 大模型润色节点。
- [ ] 审核提示节点。
- [ ] 结束节点。

约束：

- 不改变通知对象。
- 不改变截止时间。
- 不新增未提供的电话、地点、联系人、附件。
- 模板兜底或截止时间缺失时提示人工确认。

### 5.4 咨询问答分支

节点：

- [ ] 知识库检索节点。
- [ ] 咨询问答插件或基于知识库的大模型节点。
- [ ] 选择器：低置信、未命中、敏感信息。
- [ ] 结束节点或人工复核节点。

分支条件：

| 条件 | 动作 |
| --- | --- |
| `retrieval_status != "hit"` | 转人工或提示补充知识库 |
| `handoff_required == true` | 转人工 |
| `redaction.contains_sensitive_data == true` | 提示已脱敏，不复述敏感值 |
| `citations` 为空 | 不作为确定性政策答复 |

## 6. 发布与权限

- [ ] 发布范围设置为本团队成员。
- [ ] 知识库管理权限只给团队维护人员。
- [ ] 插件/API token 不展示在平台公开说明、截图或日志里。
- [ ] 演示前检查问答日志，不保留真实学生敏感信息。
- [ ] 若平台支持统计分析，演示时只展示聚合数据。

## 7. 平台验收用例

| 用例 | 输入 | 期望结果 |
| --- | --- | --- |
| 就业统计 | 上传脱敏就业 Excel | 返回统计摘要、质量提醒、下载链接 |
| 通知生成 | 请生成学院核查通知 | 返回核查通知初稿，保留对象和截止时间 |
| 知识库命中 | 学生网签后还需要纸质三方吗？ | 返回答复和来源引用 |
| 知识库未命中 | 火星校区通行证如何办理？ | 转人工，不编造流程 |
| 敏感信息 | 手机号 [示例手机号] 想咨询推荐表 | 提示已脱敏，不复述原值 |
| 权限检查 | 非团队成员访问 | 不可访问或不可管理模块 |
| 日志统计 | 查看问答日志和统计分析 | 只展示脱敏摘要和聚合数据 |

## 8. 截图留证清单

建议先生成被忽略的本地证据包和截图清单：

```bash
cd excel_dify_project
./scripts/init_platform_evidence.py
```

截图过程中可先生成缺口报告，确认还差哪些配置证据、验收用例和安全确认：

```bash
cd excel_dify_project
./scripts/platform_evidence_report.py --evidence ../platform_evidence/evidence.json --output /tmp/zhifutong_platform_evidence_gap_report.md
```

按本节截图逐项填写后，在最终提交前运行校验：

```bash
cd excel_dify_project
./scripts/platform_evidence_report.py --evidence ../platform_evidence/evidence.json --output /tmp/zhifutong_platform_evidence_gap_report.md --fail-on-incomplete
./scripts/validate_platform_evidence.py ../platform_evidence/evidence.json
```

- [ ] 智能体首页和名称。
- [ ] 推荐问题配置。
- [ ] 知识库目录。
- [ ] 就业数据分析插件配置。
- [ ] 通知生成插件配置。
- [ ] 咨询问答插件配置。
- [ ] 工作流总览。
- [ ] 就业统计成功结果。
- [ ] 通知生成成功结果。
- [ ] 咨询问答带来源结果。
- [ ] 未命中转人工结果。
- [ ] 团队权限设置。
- [ ] 问答日志和统计分析脱敏视图。

## 9. 与仓库文档对齐

平台配置完成后，需要回填或核对：

- [ ] `docs/PLATFORM_PLUGIN_SPEC.md` 与平台插件实际字段一致。
- [ ] `docs/platform/plugin_manifest.json` 通过结构校验测试。
- [ ] `docs/platform/openapi.json` 与插件 manifest 和平台实际字段一致。
- [ ] `docs/DEMO_SCRIPT.md` 与实际平台演示一致。
- [ ] `docs/PITCH_DECK_OUTLINE.md` 与平台截图一致。
- [ ] `docs/DEFENSE_SCRIPT.md` 与最终口径一致。
- [ ] `docs/API_CONTRACT.md` 与插件字段映射一致。
- [ ] `docs/dify/API_VARIABLES.md` 与平台变量命名一致。
- [ ] `docs/FINAL_DELIVERY_CHECKLIST.md` 中平台配置项全部完成。
