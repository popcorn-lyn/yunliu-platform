"""HTML templates for the lightweight demo UI."""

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

