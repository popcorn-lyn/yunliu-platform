import os
import uuid
import traceback
import re
import zipfile
import html
import xml.etree.ElementTree as ET
from io import BytesIO
from datetime import datetime
from typing import Dict, Any, List, Optional

import pandas as pd
from fastapi import FastAPI, Request, UploadFile, File
from fastapi.responses import FileResponse, JSONResponse, HTMLResponse
from fastapi.middleware.cors import CORSMiddleware

from openpyxl import load_workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter


# =========================================================
# 1. 基础配置
# =========================================================

app = FastAPI(
    title="智服通学生服务中心智能办公系统",
    description="面向学生服务中心的就业数据分析、简报生成、通知生成与咨询问答服务",
    version="3.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(BASE_DIR, "outputs")
BRIEF_DIR = os.path.join(BASE_DIR, "简报")
CONSULT_DIR = os.path.join(BASE_DIR, "咨询")
os.makedirs(OUTPUT_DIR, exist_ok=True)


# =========================================================
# 2. 首页测试接口
# =========================================================

HOME_PAGE = """
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>智服通 - 学生服务中心智能办公系统</title>
  <style>
    :root {
      color-scheme: light;
      --bg: #f6f7f9;
      --panel: #ffffff;
      --ink: #20242a;
      --muted: #667085;
      --line: #d8dee8;
      --blue: #1f5fbf;
      --blue-soft: #eaf2ff;
      --green: #197b55;
      --red: #b42318;
      --shadow: 0 10px 30px rgba(20, 35, 60, .08);
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      background: var(--bg);
      color: var(--ink);
      font-family: "Microsoft YaHei", "PingFang SC", Arial, sans-serif;
      line-height: 1.55;
    }
    header {
      background: #fff;
      border-bottom: 1px solid var(--line);
    }
    .topbar {
      max-width: 1180px;
      margin: 0 auto;
      padding: 18px 24px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
    }
    .brand h1 {
      margin: 0;
      font-size: 22px;
      font-weight: 700;
    }
    .brand p {
      margin: 2px 0 0;
      color: var(--muted);
      font-size: 13px;
    }
    main {
      max-width: 1180px;
      margin: 0 auto;
      padding: 24px;
    }
    .hero {
      display: grid;
      grid-template-columns: minmax(0, 1.15fr) minmax(280px, .85fr);
      gap: 18px;
      align-items: stretch;
      margin-bottom: 18px;
    }
    .hero-main {
      background: #ffffff;
      border: 1px solid var(--line);
      border-radius: 8px;
      box-shadow: var(--shadow);
      padding: 22px;
    }
    .hero-main h2 {
      font-size: 24px;
      margin-bottom: 8px;
    }
    .hero-main p {
      margin: 0;
      color: var(--muted);
    }
    .quick-panel {
      background: #152033;
      color: #fff;
      border-radius: 8px;
      padding: 20px;
      box-shadow: var(--shadow);
    }
    .quick-panel h2 {
      color: #fff;
      margin-bottom: 12px;
    }
    .quick-list {
      display: grid;
      gap: 8px;
    }
    .quick-item {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 9px 10px;
      border: 1px solid rgba(255,255,255,.16);
      border-radius: 6px;
      background: rgba(255,255,255,.06);
      font-size: 13px;
    }
    .quick-item b {
      font-size: 14px;
    }
    .workflow {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 10px;
      margin-top: 18px;
    }
    .work-card {
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 14px;
      background: #fbfcfe;
      min-height: 118px;
    }
    .work-card strong {
      display: block;
      margin-bottom: 6px;
      font-size: 15px;
    }
    .work-card span {
      color: var(--muted);
      font-size: 13px;
    }
    .output-strip {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 10px;
      margin: 14px 0 4px;
    }
    .output-item {
      border: 1px solid #d7e3f7;
      background: #f7faff;
      border-radius: 8px;
      padding: 12px;
      min-height: 86px;
    }
    .output-item b {
      display: block;
      margin-bottom: 4px;
      color: #123f82;
    }
    .output-item span {
      color: var(--muted);
      font-size: 13px;
    }
    .sample-row {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-top: 10px;
    }
    .sample-row button {
      border: 1px solid var(--line);
      background: #fff;
      border-radius: 6px;
      padding: 7px 10px;
      cursor: pointer;
      color: var(--ink);
    }
    .tabs {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-bottom: 18px;
    }
    .tab {
      border: 1px solid var(--line);
      background: #fff;
      color: var(--ink);
      padding: 8px 14px;
      border-radius: 6px;
      cursor: pointer;
      font-weight: 600;
    }
    .tab.active {
      background: var(--blue);
      color: #fff;
      border-color: var(--blue);
    }
    .grid {
      display: grid;
      grid-template-columns: minmax(0, 1fr) minmax(320px, 420px);
      gap: 18px;
      align-items: start;
    }
    section {
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      box-shadow: var(--shadow);
      padding: 20px;
    }
    h2 {
      margin: 0 0 14px;
      font-size: 18px;
    }
    h3 {
      margin: 18px 0 10px;
      font-size: 15px;
    }
    label {
      display: block;
      margin: 12px 0 6px;
      color: var(--muted);
      font-size: 13px;
      font-weight: 600;
    }
    input[type="file"], input[type="text"], textarea {
      width: 100%;
      border: 1px solid var(--line);
      border-radius: 6px;
      padding: 10px 12px;
      background: #fff;
      color: var(--ink);
      font: inherit;
    }
    textarea {
      min-height: 120px;
      resize: vertical;
    }
    button.primary {
      margin-top: 14px;
      background: var(--blue);
      color: #fff;
      border: 0;
      border-radius: 6px;
      padding: 10px 16px;
      font-weight: 700;
      cursor: pointer;
    }
    button.secondary {
      margin-top: 10px;
      background: var(--blue-soft);
      color: var(--blue);
      border: 1px solid #bfd6ff;
      border-radius: 6px;
      padding: 9px 14px;
      font-weight: 700;
      cursor: pointer;
    }
    .panel { display: none; }
    .panel.active { display: block; }
    .metric-grid {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 10px;
      margin: 12px 0;
    }
    .metric {
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 12px;
      background: #fbfcfe;
      min-height: 82px;
    }
    .metric b {
      display: block;
      font-size: 22px;
    }
    .metric span {
      color: var(--muted);
      font-size: 12px;
    }
    .result {
      background: #fbfcfe;
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 14px;
      white-space: pre-wrap;
      max-height: 520px;
      overflow: auto;
    }
    .hint {
      color: var(--muted);
      font-size: 13px;
      margin: 0 0 12px;
    }
    .link-row {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin: 12px 0;
    }
    a.action {
      display: inline-block;
      text-decoration: none;
      background: var(--blue-soft);
      color: var(--blue);
      border: 1px solid #bfd6ff;
      border-radius: 6px;
      padding: 8px 12px;
      font-weight: 700;
    }
    .status {
      color: var(--muted);
      font-size: 13px;
      min-height: 20px;
      margin-top: 10px;
    }
    .error { color: var(--red); }
    .ok { color: var(--green); }
    @media (max-width: 900px) {
      .hero { grid-template-columns: 1fr; }
      .workflow { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .output-strip { grid-template-columns: 1fr; }
      .grid { grid-template-columns: 1fr; }
      .metric-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .topbar { align-items: flex-start; flex-direction: column; }
    }
  </style>
</head>
<body>
  <header>
    <div class="topbar">
      <div class="brand">
        <h1>智服通 - 学生服务中心智能办公系统</h1>
        <p>就业数据分析、就业简报生成、通知生成、学生咨询问答</p>
      </div>
      <a class="action" href="/docs" target="_blank">接口文档</a>
    </div>
  </header>
  <main>
    <div class="hero">
      <div class="hero-main">
        <h2>就业数据进来，统计表、简报和提醒材料一起出来</h2>
        <p>这个工作台面向学生服务中心日常办公：先上传就业 Excel，系统自动统计毕业去向，再生成简报初稿；也可以单独生成通知、查询学生咨询问题。</p>
        <div class="workflow">
          <div class="work-card"><strong>1. 上传 Excel</strong><span>识别学院、学历、毕业去向字段</span></div>
          <div class="work-card"><strong>2. 自动统计</strong><span>生成学院、学历、未落实提醒等表格</span></div>
          <div class="work-card"><strong>3. 生成简报</strong><span>按就业简报格式输出 Word 初稿</span></div>
          <div class="work-card"><strong>4. 咨询问答</strong><span>从业务资料中检索网签、三方、档案等答案</span></div>
        </div>
      </div>
      <div class="quick-panel">
        <h2>当前能做什么</h2>
        <div class="quick-list">
          <div class="quick-item"><b>就业数据分析</b><span>上传表格</span></div>
          <div class="quick-item"><b>就业简报初稿</b><span>自动生成</span></div>
          <div class="quick-item"><b>正式通知</b><span>输入事项</span></div>
          <div class="quick-item"><b>学生咨询</b><span>检索资料</span></div>
        </div>
      </div>
    </div>
    <div class="tabs">
      <button class="tab active" data-tab="analysis">上传就业表</button>
      <button class="tab" data-tab="notice">写通知</button>
      <button class="tab" data-tab="qa">答学生问题</button>
      <button class="tab" data-tab="files">看生成文件</button>
    </div>

    <div id="analysis" class="panel active">
      <div class="grid">
        <section>
          <h2>就业数据分析与简报生成</h2>
          <p class="hint">上传包含学院、学历、毕业去向等字段的 Excel，系统会生成正式统计表，并按常用就业简报格式生成初稿。</p>
          <div class="output-strip">
            <div class="output-item"><b>正式统计表</b><span>自动生成多张汇总表，含学院、学历、未落实提醒和原始明细分类。</span></div>
            <div class="output-item"><b>就业简报 Word</b><span>按学生服务中心常见简报格式生成，可直接下载后修改。</span></div>
            <div class="output-item"><b>润色提示词</b><span>需要接大模型时，直接把提示词和初稿交给模型优化。</span></div>
          </div>
          <label for="excelFile">选择 Excel 文件</label>
          <input id="excelFile" type="file" accept=".xlsx,.xls" />
          <button class="primary" onclick="uploadExcel()">开始生成</button>
          <div id="uploadStatus" class="status"></div>
          <div id="metrics" class="metric-grid"></div>
          <div id="downloadLinks" class="link-row"></div>
          <h3>就业简报初稿</h3>
          <div id="briefText" class="result">上传数据后，这里会显示按模板生成的简报内容。</div>
        </section>
        <section>
          <h2>大模型润色提示</h2>
          <p class="hint">如果要接入大模型，可把这段提示词和简报初稿一起发送给模型，让它按你们现有公文风格润色。</p>
          <div id="llmPrompt" class="result">等待生成。</div>
        </section>
      </div>
    </div>

    <div id="notice" class="panel">
      <div class="grid">
        <section>
          <h2>通知生成</h2>
          <label for="noticeTopic">通知事项</label>
          <input id="noticeTopic" type="text" value="请各学院于本周五前报送2026届毕业生就业数据" />
          <label for="noticeAudience">发送对象</label>
          <input id="noticeAudience" type="text" value="各学部、学院" />
          <label for="noticeDeadline">截止时间</label>
          <input id="noticeDeadline" type="text" value="本周五17:00前" />
          <button class="primary" onclick="generateNotice()">生成通知</button>
          <div id="noticeStatus" class="status"></div>
        </section>
        <section>
          <h2>通知初稿</h2>
          <div id="noticeText" class="result">填写事项后生成。</div>
        </section>
      </div>
    </div>

    <div id="qa" class="panel">
      <div class="grid">
        <section>
          <h2>学生咨询问答</h2>
          <p class="hint">答案会优先从“咨询”文件夹中的业务资料检索生成，并附带可交给大模型进一步组织语言的提示。</p>
          <label for="question">学生问题</label>
          <textarea id="question">学生如何进行网签？</textarea>
          <div class="sample-row">
            <button onclick="fillQuestion('学生如何进行网签？')">网签流程</button>
            <button onclick="fillQuestion('学生申请空白三方协议后还能网签吗？')">空白三方</button>
            <button onclick="fillQuestion('学生档案信息怎么修改？')">档案修改</button>
            <button onclick="fillQuestion('学生想要解约已签约单位，怎么解约？')">解约问题</button>
          </div>
          <button class="primary" onclick="askQuestion()">查询答案</button>
          <div id="qaStatus" class="status"></div>
        </section>
        <section>
          <h2>参考答案</h2>
          <div id="answerText" class="result">输入问题后查询。</div>
        </section>
      </div>
    </div>

    <div id="files" class="panel">
      <section>
        <h2>已生成文件</h2>
        <button class="secondary" onclick="loadFiles()">刷新列表</button>
        <div id="filesStatus" class="status"></div>
        <div id="fileList" class="result">点击刷新查看。</div>
      </section>
    </div>
  </main>
  <script>
    document.querySelectorAll('.tab').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.tab').forEach(b => b.classList.remove('active'));
        document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
        btn.classList.add('active');
        document.getElementById(btn.dataset.tab).classList.add('active');
      });
    });

    function setStatus(id, text, ok) {
      const el = document.getElementById(id);
      el.textContent = text || '';
      el.className = 'status ' + (ok === true ? 'ok' : ok === false ? 'error' : '');
    }

    async function uploadExcel() {
      const file = document.getElementById('excelFile').files[0];
      if (!file) {
        setStatus('uploadStatus', '请先选择 Excel 文件。', false);
        return;
      }
      setStatus('uploadStatus', '正在分析并生成材料...', null);
      const form = new FormData();
      form.append('excel_file', file);
      const res = await fetch('/excel/analyze', { method: 'POST', body: form });
      const data = await res.json();
      if (data.status !== 'success') {
        setStatus('uploadStatus', data.message || '生成失败。', false);
        return;
      }
      setStatus('uploadStatus', '生成完成。', true);
      document.getElementById('metrics').innerHTML = [
        ['毕业生总数', data.total_count],
        ['已落实人数', data.implemented_count],
        ['未落实人数', data.unimplemented_count],
        ['落实率', data.implementation_rate]
      ].map(item => `<div class="metric"><b>${item[1]}</b><span>${item[0]}</span></div>`).join('');
      document.getElementById('downloadLinks').innerHTML = `
        <a class="action" href="${data.download_url}" target="_blank">下载统计表</a>
        <a class="action" href="${data.brief_download_url}" target="_blank">下载简报 Word</a>
      `;
      document.getElementById('briefText').textContent = data.brief_text || '';
      document.getElementById('llmPrompt').textContent = data.llm_brief_prompt || '';
    }

    async function generateNotice() {
      setStatus('noticeStatus', '正在生成...', null);
      const payload = {
        topic: document.getElementById('noticeTopic').value,
        audience: document.getElementById('noticeAudience').value,
        deadline: document.getElementById('noticeDeadline').value
      };
      const res = await fetch('/notice/generate', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(payload)
      });
      const data = await res.json();
      setStatus('noticeStatus', '生成完成。', true);
      document.getElementById('noticeText').textContent = data.notice_text;
    }

    async function askQuestion() {
      setStatus('qaStatus', '正在检索资料...', null);
      const res = await fetch('/consult/ask', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ question: document.getElementById('question').value })
      });
      const data = await res.json();
      setStatus('qaStatus', data.status === 'success' ? '已从知识资料中生成参考答案。' : '未找到合适资料。', data.status === 'success');
      document.getElementById('answerText').textContent = data.answer + '\\n\\n资料来源：\\n' + (data.sources || []).join('\\n') + '\\n\\n大模型提示词：\\n' + data.llm_prompt;
    }

    function fillQuestion(text) {
      document.getElementById('question').value = text;
    }

    async function loadFiles() {
      setStatus('filesStatus', '正在读取...', null);
      const res = await fetch('/files');
      const data = await res.json();
      setStatus('filesStatus', `共 ${data.count} 个文件。`, true);
      document.getElementById('fileList').innerHTML = data.files.map(f =>
        `<p><a href="${f.download_url}" target="_blank">${f.filename}</a>　${f.size_kb} KB</p>`
      ).join('');
    }
  </script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
async def root():
    return HOME_PAGE


@app.get("/api/status")
async def api_status():
    return {
        "status": "ok",
        "message": "智服通学生服务中心智能办公系统已启动",
        "docs": "/docs",
        "upload_api": "/excel/analyze",
        "files_api": "/files"
    }


# =========================================================
# 2.1 文档生成与知识库工具
# =========================================================

def extract_docx_text(file_path: str) -> str:
    """
    使用 Python 标准库读取 docx 正文文本。
    只解析 word/document.xml，足够支撑简报模板学习和咨询资料检索。
    """

    try:
        with zipfile.ZipFile(file_path) as zf:
            xml_bytes = zf.read("word/document.xml")
    except Exception:
        return ""

    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

    try:
        root = ET.fromstring(xml_bytes)
    except Exception:
        return ""

    paragraphs = []

    for para in root.iter(ns + "p"):
        parts = []
        for text_node in para.iter(ns + "t"):
            if text_node.text:
                parts.append(text_node.text)

        line = "".join(parts).strip()
        if line:
            paragraphs.append(line)

    return "\n".join(paragraphs)


def split_text_chunks(text: str, max_chars: int = 520) -> List[str]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    chunks = []
    current = []
    current_len = 0

    for line in lines:
        if current and current_len + len(line) > max_chars:
            chunks.append("\n".join(current))
            current = []
            current_len = 0

        current.append(line)
        current_len += len(line)

    if current:
        chunks.append("\n".join(current))

    return chunks


def load_consult_knowledge() -> List[Dict[str, str]]:
    knowledge = []

    if not os.path.isdir(CONSULT_DIR):
        return knowledge

    for filename in os.listdir(CONSULT_DIR):
        file_path = os.path.join(CONSULT_DIR, filename)
        if not os.path.isfile(file_path) or not filename.lower().endswith(".docx"):
            continue

        text = extract_docx_text(file_path)
        for chunk in split_text_chunks(text):
            knowledge.append({
                "source": filename,
                "content": chunk
            })

    return knowledge


def score_chunk(question: str, content: str) -> int:
    question = question.strip()
    if not question:
        return 0

    score = 0
    content_lower = content.lower()
    question_lower = question.lower()

    for term in re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z0-9]+", question_lower):
        if term in content_lower:
            score += len(term) * 3

    business_terms = [
        "网签", "纸质", "三方", "协议", "offer", "解约", "空白三方",
        "推荐表", "档案", "户籍", "派遣", "盖章", "签字", "就业网",
        "自助打印", "报到证", "应届生", "科研助理"
    ]

    for term in business_terms:
        if term in question and term in content:
            score += 12

    return score


def answer_consult_question(question: str) -> Dict[str, Any]:
    knowledge = load_consult_knowledge()
    scored = []

    for item in knowledge:
        score = score_chunk(question, item["content"])
        if score > 0:
            scored.append((score, item))

    scored.sort(key=lambda x: x[0], reverse=True)
    top_items = [item for _, item in scored[:3]]

    if not top_items:
        return {
            "status": "not_found",
            "answer": "暂未在现有咨询资料中检索到足够匹配的内容。建议补充对应办事指南，或转人工确认后再答复学生。",
            "sources": [],
            "llm_prompt": build_consult_llm_prompt(question, [])
        }

    source_text = "\n\n".join(item["content"] for item in top_items)
    answer = (
        "根据现有业务资料，可按以下口径答复：\n\n"
        f"{source_text}\n\n"
        "答复学生时建议提醒其以学校就业网当前页面和学生服务大厅最新要求为准；涉及个案权限、系统异常或材料缺失的，转学生文化中心220室或相关负责老师进一步核实。"
    )

    return {
        "status": "success",
        "answer": answer,
        "sources": list(dict.fromkeys(item["source"] for item in top_items)),
        "llm_prompt": build_consult_llm_prompt(question, top_items)
    }


def build_consult_llm_prompt(question: str, references: List[Dict[str, str]]) -> str:
    ref_text = "\n\n".join(
        f"资料来源：{item['source']}\n{item['content']}"
        for item in references
    ) or "现有资料未命中，请提示需要人工核实。"

    return (
        "你是高校学生服务中心咨询助手。请只依据下面的业务资料回答学生问题，"
        "不要编造流程、地点、电话或政策。回答要口语清楚、步骤明确，最后提醒以学校最新通知为准。\n\n"
        f"学生问题：{question}\n\n"
        f"业务资料：\n{ref_text}"
    )


def percent_to_float(value: Any) -> float:
    if value is None:
        return 0.0
    text = str(value).replace("%", "").strip()
    try:
        return float(text)
    except Exception:
        return 0.0


def table_row_to_int(row: pd.Series, column: str) -> int:
    try:
        return int(row.get(column, 0) or 0)
    except Exception:
        return 0


def build_employment_brief_text(
    stat: Dict[str, Any],
    final_summary_report: pd.DataFrame,
    issue_no: Optional[str] = None,
    report_date: Optional[str] = None
) -> str:
    issue_no = issue_no or datetime.now().strftime("%y%m")
    report_date = report_date or datetime.now().strftime("%Y年%m月%d日")

    total = stat["total_count"]
    implemented = stat["implemented_count"]
    unimplemented = stat["unimplemented_count"]
    rate = stat["implementation_rate"]

    total_row = final_summary_report[final_summary_report["学院名称"] == "合计"]
    total_row = total_row.iloc[0] if not total_row.empty else pd.Series(dtype=object)

    degree_sentences = []
    for degree in ["本科", "硕士", "博士"]:
        count = table_row_to_int(total_row, f"{degree}人数")
        done = table_row_to_int(total_row, f"{degree}落实人数")
        degree_rate = total_row.get(f"{degree}落实率", "0.00%")
        if count:
            degree_sentences.append(f"{degree}{count}人，已落实{done}人，毕业去向落实率{degree_rate}")

    college_summary = stat["college_summary"].copy()
    college_summary["_rate_value"] = college_summary["去向落实率"].apply(percent_to_float)
    high_colleges = college_summary.sort_values("_rate_value", ascending=False).head(5)
    low_colleges = college_summary.sort_values(["未落实人数", "_rate_value"], ascending=[False, True]).head(5)

    high_text = "、".join(
        f"{row['学院名称']}（{row['去向落实率']}）"
        for _, row in high_colleges.iterrows()
    )
    low_text = "、".join(
        f"{row['学院名称']}（未落实{int(row['未落实人数'])}人，落实率{row['去向落实率']}）"
        for _, row in low_colleges.iterrows()
    )

    degree_text = "；".join(degree_sentences) if degree_sentences else "分学历数据详见附件"

    return (
        "内部资料\n"
        "注意保管\n\n"
        f"2026届毕业生就业工作简报\n"
        f"第{issue_no}期\n\n"
        f"学生服务中心（学生就业指导中心）        {report_date}\n\n"
        "编者按：为便于学校领导了解就业工作形势和进展，加强对就业工作的指导、调度，"
        "学生服务中心（学生就业指导中心）定期编制就业工作简报，报告2026届毕业生就业工作相关情况。\n\n"
        "一、2026届毕业生就业工作进展情况\n\n"
        "1.毕业生去向落实情况\n"
        f"学校2026届纳入统计毕业生共{total}人，截至{report_date}，已落实{implemented}人，"
        f"待落实{unimplemented}人，整体毕业去向落实率{rate}。"
        f"{degree_text}。各学院（部）2026届毕业生去向落实具体情况详见附件。\n\n"
        "2.学院推进情况\n"
        f"从学院落实情况看，当前落实率较高的学院包括：{high_text}。"
        f"未落实人数较多、需重点跟进的学院包括：{low_text}。建议相关学院进一步摸清未落实学生求职、升学、出国及暂不就业等具体状态，分类建立工作台账。\n\n"
        "二、风险提示与工作建议\n\n"
        "1.强化数据核查，提升就业数据准确性。建议各学院持续核对毕业去向、学历层次、学院归属等基础字段，及时处理未登记、待就业等状态，避免因信息滞后影响整体研判。\n\n"
        "2.聚焦重点群体，开展分类指导帮扶。对未落实毕业生按照求职中、拟升学、拟出国、暂不就业等类别细化台账，结合学生实际需求提供岗位推荐、简历修改、面试辅导和政策咨询。\n\n"
        "3.压实学院责任，推动就业工作闭环。对未落实人数较多或落实率相对偏低的学院，建议开展专项调度，明确时间表、责任人和跟进措施，持续提升毕业去向落实质效。\n\n"
        "报：校领导、总会计师、党委常委、校长助理\n"
        "送：相关机关职能部门；各学部、学院\n\n"
        "附件：各学院（部）2026届毕业生签约进展表\n"
    )


def build_brief_llm_prompt(brief_text: str, stat: Dict[str, Any]) -> str:
    return (
        "你是高校学生服务中心就业简报撰写助手。请依据下方统计数据和简报初稿进行润色，"
        "保持正式、稳健、客观的校内简报文风，不改变任何统计数字，不虚构去年同期数据、招聘场次或领导活动。"
        "如需补充内容，请用“建议补充：”标注，便于老师人工确认。\n\n"
        f"统计口径：毕业生总数{stat['total_count']}人，已落实{stat['implemented_count']}人，"
        f"未落实{stat['unimplemented_count']}人，落实率{stat['implementation_rate']}。\n\n"
        f"简报初稿：\n{brief_text}"
    )


def make_simple_docx(text: str, file_path: str):
    paragraphs = [line for line in text.splitlines()]

    body_parts = []
    for line in paragraphs:
        escaped = html.escape(line)
        if not escaped:
            body_parts.append("<w:p/>")
        else:
            body_parts.append(
                "<w:p><w:r><w:t xml:space=\"preserve\">"
                + escaped
                + "</w:t></w:r></w:p>"
            )

    document_xml = (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        "<w:document xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\">"
        "<w:body>"
        + "".join(body_parts)
        + "<w:sectPr><w:pgSz w:w=\"11906\" w:h=\"16838\"/><w:pgMar w:top=\"1440\" w:right=\"1440\" w:bottom=\"1440\" w:left=\"1440\"/></w:sectPr>"
        "</w:body></w:document>"
    )

    content_types = (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        "<Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\">"
        "<Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/>"
        "<Default Extension=\"xml\" ContentType=\"application/xml\"/>"
        "<Override PartName=\"/word/document.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml\"/>"
        "</Types>"
    )

    rels = (
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
        "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">"
        "<Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\" Target=\"word/document.xml\"/>"
        "</Relationships>"
    )

    with zipfile.ZipFile(file_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", document_xml)


def build_notice_text(topic: str, audience: str, deadline: str) -> str:
    topic = (topic or "报送就业相关材料").strip()
    audience = (audience or "各学部、学院").strip()
    deadline = (deadline or "规定时间前").strip()

    return (
        f"关于{topic}的通知\n\n"
        f"{audience}：\n\n"
        f"为准确掌握毕业生就业工作进展，提升就业数据统计与分析质量，请各单位按要求完成{topic}相关工作。"
        f"现将有关事项通知如下：\n\n"
        "一、报送内容\n"
        "请各单位认真核对毕业生就业去向、签约状态、升学出国、待就业及未登记等信息，确保数据真实、完整、准确。\n\n"
        "二、报送要求\n"
        f"请于{deadline}完成报送。数据报送前应做好学院内部审核，发现异常字段、重复记录或信息缺失的，应及时更正。\n\n"
        "三、工作要求\n"
        "请各单位高度重视毕业生就业数据报送工作，明确专人负责，持续跟进未落实毕业生情况，分类做好就业指导、岗位推荐和政策咨询服务。\n\n"
        "学生服务中心（学生就业指导中心）\n"
        f"{datetime.now().strftime('%Y年%m月%d日')}"
    )


# =========================================================
# 3. 毕业去向五分类规则
# =========================================================

def classify_destination(value: Any) -> str:
    """
    将“毕业去向简称”归并为五类：
    就业 / 升学 / 出国出境 / 待就业 / 未登记

    统计口径：
    - 就业、升学、出国出境：计入去向落实
    - 待就业、未登记：不计入去向落实
    """

    if pd.isna(value):
        return "未登记"

    text = str(value).strip()

    if text == "":
        return "未登记"

    # 明确未登记
    if any(k in text for k in ["未登记", "未填报", "无", "空", "None", "nan"]):
        return "未登记"

    # 出国出境：优先判断，避免“境外升学”被归入升学
    if any(k in text for k in [
        "出国",
        "出境",
        "留学",
        "境外",
        "国外",
        "港澳台",
        "赴港",
        "赴澳",
        "赴台",
        "境外升学",
        "国外升学"
    ]):
        return "出国出境"

    # 升学
    if any(k in text for k in [
        "升学",
        "研究生",
        "考研",
        "保研",
        "硕士",
        "博士",
        "录取研究生",
        "第二学士学位",
        "专升本",
        "攻读"
    ]):
        return "升学"

    # 待就业 / 未落实
    if any(k in text for k in [
        "待就业",
        "求职中",
        "拟就业",
        "未就业",
        "暂不就业",
        "待定",
        "正在求职",
        "暂未落实",
        "未落实"
    ]):
        return "待就业"

    # 就业
    if any(k in text for k in [
        "就业",
        "签就业协议",
        "就业协议",
        "签劳动合同",
        "劳动合同",
        "其他录用形式",
        "单位就业",
        "灵活就业",
        "自由职业",
        "自主创业",
        "科研助理",
        "应征义务兵",
        "应征入伍",
        "入伍",
        "国家基层项目",
        "地方基层项目",
        "基层项目",
        "西部计划",
        "三支一扶",
        "选调生",
        "公务员",
        "事业单位",
        "企业",
        "录用"
    ]):
        return "就业"

    # 兜底：无法识别的不要计入落实，防止落实率虚高
    return "未登记"


# =========================================================
# 4. 学历字段标准化
# =========================================================

def normalize_degree(value: Any) -> str:
    """
    统一学历字段，避免生成重复列：
    本科、本科生毕业、本科毕业生、本科生
    硕士、硕士生毕业、硕士毕业生、硕士研究生
    博士、博士生毕业、博士毕业生、博士研究生

    最终统一为：
    本科 / 硕士 / 博士 / 专科 / 未知学历 / 其他原值
    """

    if pd.isna(value):
        return "未知学历"

    text = str(value).strip()

    if text == "":
        return "未知学历"

    text = (
        text.replace(" ", "")
        .replace("　", "")
        .replace("\n", "")
        .replace("\r", "")
        .replace("\t", "")
    )

    # 博士优先，避免博士研究生被误判
    if (
        "博士" in text
        or text in [
            "博",
            "博士生",
            "博士毕业",
            "博士生毕业",
            "博士毕业生",
            "博士研究生"
        ]
    ):
        return "博士"

    # 硕士
    if (
        "硕士" in text
        or text in [
            "硕",
            "硕士生",
            "硕士毕业",
            "硕士生毕业",
            "硕士毕业生",
            "硕士研究生"
        ]
    ):
        return "硕士"

    # 本科
    if (
        "本科" in text
        or text in [
            "本",
            "本科生",
            "本科毕业",
            "本科生毕业",
            "本科毕业生"
        ]
    ):
        return "本科"

    # 专科 / 高职
    if "专科" in text or "高职" in text:
        return "专科"

    return text


# =========================================================
# 5. 字段名自动识别
# =========================================================

def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    自动识别并标准化字段名。
    最终必须得到：
    学院名称、学历、毕业去向简称
    """

    df = df.copy()

    # 清理列名
    df.columns = [
        str(c).strip().replace("\n", "").replace("\r", "")
        for c in df.columns
    ]

    possible_college_cols = [
        "学院名称",
        "学院",
        "学院简称",
        "院系",
        "院系名称",
        "培养单位",
        "单位名称",
        "所在学院"
    ]

    possible_degree_cols = [
        "学历",
        "学历层次",
        "培养层次",
        "层次",
        "学生层次"
    ]

    possible_destination_cols = [
        "毕业去向简称",
        "毕业去向",
        "去向简称",
        "就业去向",
        "就业去向简称",
        "毕业去向代码名称",
        "毕业去向名称",
        "去向落实情况"
    ]

    def find_column(possible_names: List[str]) -> Optional[str]:
        for name in possible_names:
            if name in df.columns:
                return name
        return None

    college_col = find_column(possible_college_cols)
    degree_col = find_column(possible_degree_cols)
    destination_col = find_column(possible_destination_cols)

    column_map = {}

    if college_col:
        column_map[college_col] = "学院名称"
    if degree_col:
        column_map[degree_col] = "学历"
    if destination_col:
        column_map[destination_col] = "毕业去向简称"

    df = df.rename(columns=column_map)

    required_columns = ["学院名称", "学历", "毕业去向简称"]
    missing_columns = [col for col in required_columns if col not in df.columns]

    if missing_columns:
        raise ValueError(
            "Excel 缺少必要字段：{}。当前识别到的字段有：{}。请确认表头是否包含“学院名称 / 学历 / 毕业去向简称”或等价字段。".format(
                missing_columns,
                list(df.columns)
            )
        )

    return df


# =========================================================
# 6. 基础数据清洗
# =========================================================

def prepare_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """
    清洗并补充统计字段：
    学院名称、学历、毕业去向简称、去向分类、是否落实
    """

    df = normalize_columns(df)

    df = df.copy()

    df["学院名称"] = df["学院名称"].fillna("未知学院").astype(str).str.strip()

    # 关键修改：统一学历字段，避免“本科 / 本科生毕业”等重复生成列
    df["学历"] = df["学历"].apply(normalize_degree)

    df["毕业去向简称"] = df["毕业去向简称"].fillna("").astype(str).str.strip()

    # 去除完全空白行
    df = df[
        ~(
            (df["学院名称"] == "") &
            (df["学历"] == "") &
            (df["毕业去向简称"] == "")
        )
    ].copy()

    df["学院名称"] = df["学院名称"].replace("", "未知学院")
    df["学历"] = df["学历"].replace("", "未知学历")

    df["去向分类"] = df["毕业去向简称"].apply(classify_destination)
    df["是否落实"] = df["去向分类"].isin(["就业", "升学", "出国出境"])

    return df


# =========================================================
# 7. 核心统计函数
# =========================================================

def build_statistics(df: pd.DataFrame) -> Dict[str, Any]:
    """
    构建各类统计表。
    """

    original_rows = len(df)
    df = prepare_dataframe(df)
    included_rows = len(df)

    category_cols = ["就业", "升学", "出国出境", "待就业", "未登记"]

    # -----------------------------------------------------
    # 7.1 学院 × 学历 × 五类去向统计
    # -----------------------------------------------------
    college_degree_summary = pd.pivot_table(
        df,
        index=["学院名称", "学历"],
        columns="去向分类",
        values="毕业去向简称",
        aggfunc="count",
        fill_value=0
    ).reset_index()

    for col in category_cols:
        if col not in college_degree_summary.columns:
            college_degree_summary[col] = 0

    college_degree_summary["小计"] = college_degree_summary[category_cols].sum(axis=1)
    college_degree_summary["去向落实人数"] = college_degree_summary[["就业", "升学", "出国出境"]].sum(axis=1)
    college_degree_summary["未落实人数"] = college_degree_summary[["待就业", "未登记"]].sum(axis=1)
    college_degree_summary["去向落实率"] = college_degree_summary.apply(
        lambda x: f"{x['去向落实人数'] / x['小计']:.2%}" if x["小计"] else "0.00%",
        axis=1
    )

    college_degree_summary = college_degree_summary[
        [
            "学院名称",
            "学历",
            "就业",
            "升学",
            "出国出境",
            "待就业",
            "未登记",
            "小计",
            "去向落实人数",
            "未落实人数",
            "去向落实率"
        ]
    ]

    # -----------------------------------------------------
    # 7.2 学历汇总
    # -----------------------------------------------------
    degree_summary = pd.pivot_table(
        df,
        index=["学历"],
        columns="去向分类",
        values="毕业去向简称",
        aggfunc="count",
        fill_value=0
    ).reset_index()

    for col in category_cols:
        if col not in degree_summary.columns:
            degree_summary[col] = 0

    degree_summary["小计"] = degree_summary[category_cols].sum(axis=1)
    degree_summary["去向落实人数"] = degree_summary[["就业", "升学", "出国出境"]].sum(axis=1)
    degree_summary["未落实人数"] = degree_summary[["待就业", "未登记"]].sum(axis=1)
    degree_summary["去向落实率"] = degree_summary.apply(
        lambda x: f"{x['去向落实人数'] / x['小计']:.2%}" if x["小计"] else "0.00%",
        axis=1
    )

    degree_summary = degree_summary[
        [
            "学历",
            "就业",
            "升学",
            "出国出境",
            "待就业",
            "未登记",
            "小计",
            "去向落实人数",
            "未落实人数",
            "去向落实率"
        ]
    ]

    # -----------------------------------------------------
    # 7.3 学院汇总
    # -----------------------------------------------------
    college_summary = pd.pivot_table(
        df,
        index=["学院名称"],
        columns="去向分类",
        values="毕业去向简称",
        aggfunc="count",
        fill_value=0
    ).reset_index()

    for col in category_cols:
        if col not in college_summary.columns:
            college_summary[col] = 0

    college_summary["小计"] = college_summary[category_cols].sum(axis=1)
    college_summary["去向落实人数"] = college_summary[["就业", "升学", "出国出境"]].sum(axis=1)
    college_summary["未落实人数"] = college_summary[["待就业", "未登记"]].sum(axis=1)
    college_summary["去向落实率"] = college_summary.apply(
        lambda x: f"{x['去向落实人数'] / x['小计']:.2%}" if x["小计"] else "0.00%",
        axis=1
    )

    college_summary = college_summary[
        [
            "学院名称",
            "就业",
            "升学",
            "出国出境",
            "待就业",
            "未登记",
            "小计",
            "去向落实人数",
            "未落实人数",
            "去向落实率"
        ]
    ]

    # -----------------------------------------------------
    # 7.4 未落实提醒
    # -----------------------------------------------------
    unimplemented_summary = college_summary.sort_values(
        by=["未落实人数", "小计"],
        ascending=[False, False]
    ).reset_index(drop=True)

    # -----------------------------------------------------
    # 7.5 原始明细
    # -----------------------------------------------------
    detail = df.copy()
    detail["是否落实"] = detail["是否落实"].map({True: "是", False: "否"})

    # -----------------------------------------------------
    # 7.6 总体汇总
    # -----------------------------------------------------
    employed_count = int((df["去向分类"] == "就业").sum())
    further_study_count = int((df["去向分类"] == "升学").sum())
    abroad_count = int((df["去向分类"] == "出国出境").sum())
    waiting_count = int((df["去向分类"] == "待就业").sum())
    unregistered_count = int((df["去向分类"] == "未登记").sum())

    total_count = int(
        employed_count
        + further_study_count
        + abroad_count
        + waiting_count
        + unregistered_count
    )

    implemented_count = int(employed_count + further_study_count + abroad_count)
    unimplemented_count = int(waiting_count + unregistered_count)

    implementation_rate = f"{implemented_count / total_count:.2%}" if total_count else "0.00%"

    overall_summary = pd.DataFrame(
        [
            ["原始数据行数", original_rows],
            ["纳入统计行数", included_rows],
            ["学院数量", int(df["学院名称"].nunique())],
            ["学历类别数量", int(df["学历"].nunique())],
            ["毕业生总数", total_count],
            ["就业人数", employed_count],
            ["升学人数", further_study_count],
            ["出国出境人数", abroad_count],
            ["待就业人数", waiting_count],
            ["未登记人数", unregistered_count],
            ["去向落实人数", implemented_count],
            ["未落实人数", unimplemented_count],
            ["去向落实率", implementation_rate],
            ["生成时间", datetime.now().strftime("%Y-%m-%d %H:%M:%S")],
        ],
        columns=["指标", "数值"]
    )

    return {
        "original_rows": original_rows,
        "included_rows": included_rows,
        "college_count": int(df["学院名称"].nunique()),
        "degree_count": int(df["学历"].nunique()),
        "total_count": total_count,
        "employed_count": employed_count,
        "further_study_count": further_study_count,
        "abroad_count": abroad_count,
        "waiting_count": waiting_count,
        "unregistered_count": unregistered_count,
        "implemented_count": implemented_count,
        "unimplemented_count": unimplemented_count,
        "implementation_rate": implementation_rate,
        "overall_summary": overall_summary,
        "college_degree_summary": college_degree_summary,
        "degree_summary": degree_summary,
        "college_summary": college_summary,
        "unimplemented_summary": unimplemented_summary,
        "detail": detail,
    }


# =========================================================
# 8. 最终汇总报表：学院 × 学历 × 人数/落实人数/落实率
# =========================================================

def build_final_summary_report(df: pd.DataFrame) -> pd.DataFrame:
    """
    生成最终正式报表：
    各学院 × 本科/硕士/博士/总计 × 人数/落实人数/落实率

    注意：
    最终主表固定只显示本科、硕士、博士。
    其他学历不会额外追加到主表中，避免出现“本科生毕业”等重复列。
    如需查看其他学历，可在“学历汇总”和“学院学历去向统计”中核查。
    """

    df = prepare_dataframe(df)

    # 最终主表固定显示这三类
    final_degree_order = ["本科", "硕士", "博士"]

    fixed_columns = [
        "学院名称",
        "本科人数", "本科落实人数", "本科落实率",
        "硕士人数", "硕士落实人数", "硕士落实率",
        "博士人数", "博士落实人数", "博士落实率",
        "总计人数", "总计落实人数", "总计落实率"
    ]

    colleges = sorted(df["学院名称"].dropna().unique())

    rows = []

    for college in colleges:
        row = {"学院名称": college}
        college_df = df[df["学院名称"] == college]

        total_count = 0
        total_implemented = 0

        for degree in final_degree_order:
            sub_df = college_df[college_df["学历"] == degree]

            count = int(len(sub_df))
            implemented = int(sub_df["是否落实"].sum())
            rate = f"{implemented / count:.2%}" if count else "0.00%"

            row[f"{degree}人数"] = count
            row[f"{degree}落实人数"] = implemented
            row[f"{degree}落实率"] = rate

            total_count += count
            total_implemented += implemented

        row["总计人数"] = total_count
        row["总计落实人数"] = total_implemented
        row["总计落实率"] = f"{total_implemented / total_count:.2%}" if total_count else "0.00%"

        rows.append(row)

    report_df = pd.DataFrame(rows)

    if report_df.empty:
        return pd.DataFrame(columns=fixed_columns)

    # 合计行
    total_row = {"学院名称": "合计"}

    for degree in final_degree_order:
        count_col = f"{degree}人数"
        implemented_col = f"{degree}落实人数"
        rate_col = f"{degree}落实率"

        total_count = int(report_df[count_col].sum())
        total_implemented = int(report_df[implemented_col].sum())

        total_row[count_col] = total_count
        total_row[implemented_col] = total_implemented
        total_row[rate_col] = f"{total_implemented / total_count:.2%}" if total_count else "0.00%"

    total_count = int(report_df["总计人数"].sum())
    total_implemented = int(report_df["总计落实人数"].sum())

    total_row["总计人数"] = total_count
    total_row["总计落实人数"] = total_implemented
    total_row["总计落实率"] = f"{total_implemented / total_count:.2%}" if total_count else "0.00%"

    report_df = pd.concat([report_df, pd.DataFrame([total_row])], ignore_index=True)

    # 强制固定列顺序，避免出现额外学历列
    report_df = report_df[fixed_columns]

    return report_df


# =========================================================
# 9. 学院学历去向统计：学院 × 学历 × 五类去向
# =========================================================

def build_college_degree_destination_report(df: pd.DataFrame) -> pd.DataFrame:
    """
    生成学院 × 学历 × 五类毕业去向统计表：
    就业 / 升学 / 出国出境 / 待就业 / 未登记
    """

    df = prepare_dataframe(df)

    category_cols = ["就业", "升学", "出国出境", "待就业", "未登记"]

    pivot = pd.pivot_table(
        df,
        index=["学院名称", "学历"],
        columns="去向分类",
        values="毕业去向简称",
        aggfunc="count",
        fill_value=0
    ).reset_index()

    for col in category_cols:
        if col not in pivot.columns:
            pivot[col] = 0

    pivot["小计"] = pivot[category_cols].sum(axis=1)
    pivot["落实人数"] = pivot[["就业", "升学", "出国出境"]].sum(axis=1)
    pivot["未落实人数"] = pivot[["待就业", "未登记"]].sum(axis=1)
    pivot["落实率"] = pivot.apply(
        lambda x: f"{x['落实人数'] / x['小计']:.2%}" if x["小计"] else "0.00%",
        axis=1
    )

    pivot = pivot[
        [
            "学院名称",
            "学历",
            "就业",
            "升学",
            "出国出境",
            "待就业",
            "未登记",
            "小计",
            "落实人数",
            "未落实人数",
            "落实率"
        ]
    ]

    return pivot


# =========================================================
# 10. Excel 美化
# =========================================================

def beautify_excel(file_path: str):
    wb = load_workbook(file_path)

    header_fill = PatternFill("solid", fgColor="D9EAF7")
    total_fill = PatternFill("solid", fgColor="FFF2CC")
    header_font = Font(color="000000", bold=True)
    normal_font = Font(color="000000")
    bold_font = Font(color="000000", bold=True)

    center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    left = Alignment(horizontal="left", vertical="center", wrap_text=True)

    thin = Side(style="thin", color="000000")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for ws in wb.worksheets:
        ws.freeze_panes = "B2"

        # 全表基础样式
        for row in ws.iter_rows():
            for cell in row:
                cell.font = normal_font
                cell.alignment = center
                cell.border = border

        # 表头样式
        if ws.max_row >= 1:
            for cell in ws[1]:
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = center
                cell.border = border

        # 第一列左对齐
        for row in ws.iter_rows():
            if len(row) > 0:
                row[0].alignment = left

        # 合计行 / 总计行高亮
        for row in ws.iter_rows():
            first_cell_value = str(row[0].value) if row[0].value is not None else ""
            if first_cell_value in ["合计", "总计"]:
                for cell in row:
                    cell.fill = total_fill
                    cell.font = bold_font
                    cell.border = border

        # 自动筛选
        if ws.max_row >= 1 and ws.max_column >= 1:
            ws.auto_filter.ref = ws.dimensions

        # 自动列宽
        for col in ws.columns:
            max_length = 0
            col_letter = get_column_letter(col[0].column)

            for cell in col:
                value = "" if cell.value is None else str(cell.value)
                max_length = max(max_length, len(value))

            ws.column_dimensions[col_letter].width = min(max_length + 4, 32)

        # 行高
        for row_idx in range(1, ws.max_row + 1):
            ws.row_dimensions[row_idx].height = 24

    wb.save(file_path)


# =========================================================
# 11. 从 Request 中兜底读取上传文件
# =========================================================

async def get_upload_file_from_request(request: Request):
    """
    兜底读取上传文件。
    用于兼容不同前端或自动化工具上传文件字段名不固定的情况。
    """

    form = await request.form()
    received_fields = list(form.keys())

    possible_file_fields = [
        "excel_file",
        "file",
        "upload_file",
        "excel",
        "data",
        "document"
    ]

    upload_file = None
    used_field_name = None

    for field_name in possible_file_fields:
        if field_name in form:
            candidate = form[field_name]
            if hasattr(candidate, "filename") and hasattr(candidate, "read"):
                upload_file = candidate
                used_field_name = field_name
                break

    if upload_file is None:
        for field_name, candidate in form.items():
            if hasattr(candidate, "filename") and hasattr(candidate, "read"):
                upload_file = candidate
                used_field_name = field_name
                break

    if upload_file is None:
        raise ValueError(
            f"未收到上传文件。后端实际收到的字段名为：{received_fields}。"
            f"请检查请求 Body 是否为 multipart/form-data，文件字段是否正确传入。"
        )

    return upload_file, used_field_name, received_fields


# =========================================================
# 12. 主接口：上传 Excel 并生成正式统计
# =========================================================

@app.post("/excel/analyze")
@app.post("/excel/daily-dispatch")
async def analyze_excel(
    request: Request,
    excel_file: UploadFile = File(None),
    file: UploadFile = File(None)
):
    try:
        # 优先读取明确字段，方便网页、Swagger 和外部系统使用
        if excel_file is not None:
            upload_file = excel_file
            used_field_name = "excel_file"
            received_fields = ["excel_file"]
        elif file is not None:
            upload_file = file
            used_field_name = "file"
            received_fields = ["file"]
        else:
            upload_file, used_field_name, received_fields = await get_upload_file_from_request(request)

        filename = upload_file.filename or "uploaded.xlsx"

        if not filename.lower().endswith((".xlsx", ".xls")):
            return JSONResponse(
                status_code=200,
                content={
                    "status": "error",
                    "message": f"文件格式不支持：{filename}。请上传 .xlsx 或 .xls 文件。",
                    "received_field": used_field_name,
                    "received_fields": received_fields,
                }
            )

        file_bytes = await upload_file.read()

        if not file_bytes:
            return JSONResponse(
                status_code=200,
                content={
                    "status": "error",
                    "message": "上传文件为空，请重新上传 Excel 文件。",
                    "received_field": used_field_name,
                    "received_fields": received_fields,
                }
            )

        # 读取 Excel
        if filename.lower().endswith(".xls"):
            # 旧版 xls 需要安装 xlrd
            df = pd.read_excel(BytesIO(file_bytes), engine="xlrd")
        else:
            df = pd.read_excel(BytesIO(file_bytes), engine="openpyxl")

        # 构建统计结果
        stat = build_statistics(df)

        # 构建正式报表
        final_summary_report = build_final_summary_report(df)
        college_degree_destination_report = build_college_degree_destination_report(df)

        # 生成输出文件名
        file_id = str(uuid.uuid4())[:8]
        now_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_filename = f"毕业去向正式统计_{now_str}_{file_id}.xlsx"
        output_path = os.path.join(OUTPUT_DIR, output_filename)

        # 写入多 Sheet Excel
        with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
            final_summary_report.to_excel(writer, sheet_name="最终汇总报表", index=False)
            college_degree_destination_report.to_excel(writer, sheet_name="学院学历去向统计", index=False)
            stat["overall_summary"].to_excel(writer, sheet_name="总体汇总", index=False)
            stat["degree_summary"].to_excel(writer, sheet_name="学历汇总", index=False)
            stat["college_summary"].to_excel(writer, sheet_name="学院汇总", index=False)
            stat["unimplemented_summary"].to_excel(writer, sheet_name="未落实提醒", index=False)
            stat["detail"].to_excel(writer, sheet_name="原始明细_含分类", index=False)

        # 美化 Excel
        beautify_excel(output_path)

        # 生成就业简报初稿
        brief_text = build_employment_brief_text(stat, final_summary_report)
        brief_filename = f"就业工作简报初稿_{now_str}_{file_id}.docx"
        brief_path = os.path.join(OUTPUT_DIR, brief_filename)
        make_simple_docx(brief_text, brief_path)
        llm_brief_prompt = build_brief_llm_prompt(brief_text, stat)

        # 下载链接
        base_url = str(request.base_url).rstrip("/")
        download_url = f"{base_url}/download/{output_filename}"
        brief_download_url = f"{base_url}/download/{brief_filename}"

        top_unimplemented = stat["unimplemented_summary"].head(10).to_dict(orient="records")
        degree_summary = stat["degree_summary"].to_dict(orient="records")

        return {
            "status": "success",
            "message": "毕业去向统计与就业简报初稿生成完成",
            "received_field": used_field_name,
            "received_fields": received_fields,
            "original_filename": filename,
            "original_rows": stat["original_rows"],
            "included_rows": stat["included_rows"],
            "college_count": stat["college_count"],
            "degree_count": stat["degree_count"],
            "total_count": stat["total_count"],
            "employed_count": stat["employed_count"],
            "further_study_count": stat["further_study_count"],
            "abroad_count": stat["abroad_count"],
            "waiting_count": stat["waiting_count"],
            "unregistered_count": stat["unregistered_count"],
            "implemented_count": stat["implemented_count"],
            "unimplemented_count": stat["unimplemented_count"],
            "implementation_rate": stat["implementation_rate"],
            "degree_summary": degree_summary,
            "top_unimplemented": top_unimplemented,
            "download_url": download_url,
            "output_filename": output_filename,
            "brief_text": brief_text,
            "brief_download_url": brief_download_url,
            "brief_filename": brief_filename,
            "llm_brief_prompt": llm_brief_prompt,
            "sheets": [
                "最终汇总报表",
                "学院学历去向统计",
                "总体汇总",
                "学历汇总",
                "学院汇总",
                "未落实提醒",
                "原始明细_含分类"
            ]
        }

    except Exception as e:
        error_detail = traceback.format_exc()

        return JSONResponse(
            status_code=200,
            content={
                "status": "error",
                "message": str(e),
                "error_detail": error_detail,
            }
        )


# =========================================================
# 13. 简报、通知与咨询接口
# =========================================================

@app.post("/notice/generate")
async def generate_notice(request: Request):
    try:
        data = await request.json()
    except Exception:
        data = {}

    notice_text = build_notice_text(
        topic=data.get("topic", ""),
        audience=data.get("audience", ""),
        deadline=data.get("deadline", "")
    )

    return {
        "status": "success",
        "notice_text": notice_text,
        "llm_prompt": (
            "请将以下通知初稿润色为高校行政通知文风，要求标题准确、事项清楚、语气正式，"
            "不要改变时间、对象和核心要求。\n\n"
            + notice_text
        )
    }


@app.post("/consult/ask")
async def consult_ask(request: Request):
    try:
        data = await request.json()
    except Exception:
        data = {}

    question = (data.get("question") or "").strip()

    if not question:
        return {
            "status": "error",
            "answer": "请先输入学生问题。",
            "sources": [],
            "llm_prompt": ""
        }

    return answer_consult_question(question)


# =========================================================
# 14. 下载接口
# =========================================================

@app.get("/download/{filename}")
async def download_file(filename: str):
    filename = os.path.basename(filename)
    file_path = os.path.join(OUTPUT_DIR, filename)

    if not os.path.exists(file_path):
        return JSONResponse(
            status_code=404,
            content={
                "status": "error",
                "message": "文件不存在或已被清理",
                "filename": filename,
            }
        )

    return FileResponse(
        path=file_path,
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


# =========================================================
# 15. 查看已生成文件
# =========================================================

@app.get("/files")
async def list_files(request: Request):
    files = []

    base_url = str(request.base_url).rstrip("/")

    for filename in os.listdir(OUTPUT_DIR):
        file_path = os.path.join(OUTPUT_DIR, filename)

        if os.path.isfile(file_path):
            files.append({
                "filename": filename,
                "size_kb": round(os.path.getsize(file_path) / 1024, 2),
                "download_url": f"{base_url}/download/{filename}"
            })

    files = sorted(files, key=lambda x: x["filename"], reverse=True)

    return {
        "status": "success",
        "count": len(files),
        "files": files
    }
