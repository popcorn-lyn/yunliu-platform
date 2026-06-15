# 智服通参赛材料包

本文件是评审、答辩、演示和部署材料的统一入口。建议比赛提交时将本页作为 README 后的第一份阅读材料。

## 1. 评委阅读顺序

1. `docs/PROJECT_BRIEF.md`：先看项目定位、痛点、方案和价值。
2. `docs/DEMO_SCRIPT.md`：了解 5 分钟现场演示怎么跑通。
3. `docs/PITCH_DECK_OUTLINE.md`：对齐 10-12 页答辩 PPT 内容。
4. `docs/DEFENSE_SCRIPT.md`：准备 8 分钟正式陈述和追问口径。
5. `docs/ARCHITECTURE.md`：查看 FastAPI、Dify、多智能体和安全边界。
6. `docs/SECURITY_BASELINE.md`：确认隐私保护、安全默认值和风险边界。
7. `docs/DEPLOYMENT.md`：确认本地、容器和公开部署方式。

## 2. 演示主线

演示建议按“数据到材料到咨询”的顺序推进：

1. 打开智服通工作台。
2. 下载或载入脱敏样例就业 Excel。
3. 上传样例文件，展示统计结果、质量评分、风险提醒和图表数据。
4. 下载统计 Excel 和就业简报 Word。
5. 生成核查通知或催报通知。
6. 提问咨询场景，展示来源引用、转人工和敏感信息处理。
7. 说明 API token、RBAC、审计日志和 Docker/CI 交付基础。

## 3. 材料清单

| 类型 | 文件 | 用途 |
| --- | --- | --- |
| 项目说明 | `docs/PROJECT_BRIEF.md` | 提交评审、概括项目全貌 |
| 演示脚本 | `docs/DEMO_SCRIPT.md` | 5 分钟现场演示 |
| PPT 大纲 | `docs/PITCH_DECK_OUTLINE.md` | 制作答辩幻灯片 |
| 答辩稿 | `docs/DEFENSE_SCRIPT.md` | 8 分钟正式陈述 |
| 最终清单 | `docs/FINAL_DELIVERY_CHECKLIST.md` | 提交前核对 |
| 架构说明 | `docs/ARCHITECTURE.md` | 技术方案说明 |
| 部署说明 | `docs/DEPLOYMENT.md` | 本地和容器部署 |
| 安全基线 | `docs/SECURITY_BASELINE.md` | 隐私与安全边界 |
| 审计说明 | `docs/SECURITY_AUDIT.md` | 审计事件和留存 |
| API 契约 | `docs/API_CONTRACT.md` | Dify 与后端集成 |
| 错误码 | `docs/ERROR_CODES.md` | 错误响应说明 |
| Dify 蓝图 | `docs/dify/WORKFLOW_BLUEPRINT.md` | 多智能体编排说明 |
| Dify 变量 | `docs/dify/API_VARIABLES.md` | 节点输入输出字段 |

## 4. 建议提交包结构

```text
yunliu-platform/
  README.md
  .env.example
  .github/workflows/python-ci.yml
  excel_dify_project/
    main.py
    requirements.txt
    requirements-dev.txt
    scripts/check.sh
    sample_data/
    static/
    zhifutong/
    tests/
  docs/
    COMPETITION_PACKAGE.md
    PROJECT_BRIEF.md
    DEMO_SCRIPT.md
    PITCH_DECK_OUTLINE.md
    DEFENSE_SCRIPT.md
    FINAL_DELIVERY_CHECKLIST.md
    ARCHITECTURE.md
    SECURITY_BASELINE.md
    DEPLOYMENT.md
    dify/
```

## 5. 交付口径

- 这是一个学生服务中心多智能体办公系统，不是单点聊天机器人。
- 统计数字由确定性程序生成，LLM 不负责计算就业率。
- Dify 工作流用于编排就业数据分析、咨询问答、材料生成和审核校验。
- 脱敏样例用于演示，真实学生数据不应进入仓库或外部模型。
- 审计日志用于追踪行为，不记录原始个人信息。
