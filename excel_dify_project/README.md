# 智服通 - 学生服务中心智能办公系统

本项目面向学生服务中心办公场景，提供就业数据分析、就业简报生成、通知生成和学生咨询问答能力。

## 已实现功能

- 上传就业 Excel，自动识别学院、学历、毕业去向等字段。
- 生成毕业去向正式统计表，包含多 Sheet 汇总结果。
- 按 `简报` 文件夹中的常见就业简报风格生成就业工作简报 Word 初稿。
- 根据统计结果生成可交给大模型润色的提示词。
- 根据输入事项生成正式通知初稿。
- 从 `咨询` 文件夹中的 Word 资料检索学生常见问题答案。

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

1. 进入首页“就业数据分析”。
2. 上传就业数据 Excel。
3. 下载统计表和就业简报 Word 初稿。
4. 查看页面右侧的大模型润色提示词。
5. 进入“通知生成”，输入事项并生成通知。
6. 进入“学生咨询问答”，输入网签、三方、档案、解约等问题查看参考答案。

## 后续可接大模型的位置

- 就业简报润色：使用上传接口返回的 `llm_brief_prompt`。
- 通知润色：使用 `/notice/generate` 返回的 `llm_prompt`。
- 学生咨询问答：使用 `/consult/ask` 返回的 `llm_prompt`，并要求模型只依据检索资料回答。
