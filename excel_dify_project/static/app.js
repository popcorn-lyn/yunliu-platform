(function () {
  "use strict";

  const state = {
    demoIndex: 0,
    sampleFile: null,
    uploading: false,
  };

  const demoSteps = [
    {
      key: "analysis",
      tab: "analysis",
      target: "#analysis-section",
      label: "数据分析",
      note: "上传就业 Excel，生成统计结果。",
    },
    {
      key: "brief",
      tab: "analysis",
      target: "#briefPreview",
      label: "简报",
      note: "检查简报初稿和润色提示。",
    },
    {
      key: "notice",
      tab: "notice",
      target: "#notice-section",
      label: "通知",
      note: "生成正式通知初稿。",
    },
    {
      key: "qa",
      tab: "qa",
      target: "#qa-section",
      label: "咨询",
      note: "检索咨询资料并核对引用。",
    },
    {
      key: "files",
      tab: "files",
      target: "#files-section",
      label: "文件",
      note: "刷新统计表和简报下载列表。",
    },
  ];

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  document.addEventListener("DOMContentLoaded", init);

  function init() {
    renderDemoSteps();
    bindTabs();
    bindActions();
    setDemoStep(0, false);
  }

  function bindTabs() {
    $$(".tab").forEach((button) => {
      button.addEventListener("click", () => activateTab(button.dataset.tab));
    });
  }

  function bindActions() {
    $("#excelFile").addEventListener("change", updateSelectedFile);
    $("#uploadButton").addEventListener("click", () => uploadExcel());
    $("#sampleDataButton").addEventListener("click", () => loadSampleData({ autoUpload: false }));
    $("#demoSampleButton").addEventListener("click", () => loadSampleData({ autoUpload: true }));
    $("#demoStartButton").addEventListener("click", () => setDemoStep(0, true));
    $("#demoNextButton").addEventListener("click", nextDemoStep);
    $("#noticeForm").addEventListener("submit", (event) => {
      event.preventDefault();
      generateNotice();
    });
    $("#askButton").addEventListener("click", askQuestion);
    $("#filesButton").addEventListener("click", loadFiles);
    $$(".chip[data-question]").forEach((button) => {
      button.addEventListener("click", () => {
        $("#question").value = button.dataset.question || "";
      });
    });
  }

  function activateTab(tabName) {
    $$(".tab").forEach((button) => {
      button.classList.toggle("active", button.dataset.tab === tabName);
    });
    $$(".panel").forEach((panel) => {
      panel.classList.toggle("active", panel.id === tabName);
    });
  }

  function renderDemoSteps() {
    $("#demoSteps").innerHTML = demoSteps
      .map((step, index) => (
        `<button class="demo-step" type="button" data-demo-index="${index}">
          <b>${index + 1}. ${escapeHtml(step.label)}</b>
          <span>${escapeHtml(step.note)}</span>
        </button>`
      ))
      .join("");

    $$(".demo-step").forEach((button) => {
      button.addEventListener("click", () => setDemoStep(Number(button.dataset.demoIndex), true));
    });
  }

  function nextDemoStep() {
    setDemoStep((state.demoIndex + 1) % demoSteps.length, true);
  }

  function setDemoStep(index, scrollIntoView) {
    state.demoIndex = index;
    const step = demoSteps[index];
    activateTab(step.tab);
    $$(".demo-step").forEach((item, itemIndex) => {
      item.classList.toggle("active", itemIndex === index);
    });
    $("#demoDescription").textContent = step.note;

    if (scrollIntoView) {
      const target = $(step.target);
      if (target) {
        target.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    }
  }

  async function loadSampleData(options) {
    const autoUpload = Boolean(options && options.autoUpload);
    const sampleUrl = "/sample-data/employment.xlsx";
    const input = $("#excelFile");

    try {
      setStatus("uploadStatus", "正在载入脱敏样例数据...", "pending");
      const response = await fetch(buildApiUrl(sampleUrl));
      if (!response.ok) {
        throw new Error(`样例数据下载失败（${response.status}）。`);
      }

      const blob = await response.blob();
      const file = new File([blob], "employment_sample_anonymized.xlsx", {
        type: blob.type || "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      });

      state.sampleFile = file;
      if (typeof DataTransfer !== "undefined") {
        const transfer = new DataTransfer();
        transfer.items.add(file);
        input.files = transfer.files;
      }
      input.dispatchEvent(new Event("change", { bubbles: true }));
      setStatus("uploadStatus", "已载入脱敏样例数据，可直接开始生成。", true);

      if (autoUpload) {
        await uploadExcel();
      }
    } catch (error) {
      setStatus("uploadStatus", getErrorMessage(error), false);
    }
  }

  function updateSelectedFile() {
    const input = $("#excelFile");
    const file = input.files && input.files[0] ? input.files[0] : state.sampleFile;
    state.sampleFile = file || null;
    $("#selectedFileText").textContent = file ? `${file.name} · ${formatBytes(file.size)}` : "未选择文件";
  }

  async function uploadExcel() {
    if (state.uploading) {
      return;
    }

    const input = $("#excelFile");
    const file = input.files && input.files[0] ? input.files[0] : state.sampleFile;
    if (!file) {
      setStatus("uploadStatus", "请先选择 Excel 文件或载入脱敏样例数据。", false);
      return;
    }

    const form = new FormData();
    form.append("excel_file", file);

    try {
      state.uploading = true;
      setBusy("#uploadButton", true);
      setBusy("#demoSampleButton", true);
      setStatus("uploadStatus", "正在分析数据、生成统计表和就业简报...", "pending");

      const data = await apiFetch("/excel/analyze", {
        method: "POST",
        body: form,
      });

      if (data.status !== "success") {
        throw new Error(data.message || "生成失败。");
      }

      setStatus("uploadStatus", data.message || "生成完成。", true);
      renderMetrics(data);
      renderDownloads(data);
      renderBrief(data);
      renderBriefReview(data);
      renderQualityPreview(data);
      renderChartPreview(data.chart_data || {});
      setDemoStep(1, false);
    } catch (error) {
      setStatus("uploadStatus", getErrorMessage(error), false);
    } finally {
      state.uploading = false;
      setBusy("#uploadButton", false);
      setBusy("#demoSampleButton", false);
    }
  }

  async function generateNotice() {
    const payload = {
      notice_type: $("#noticeType").value,
      topic: $("#noticeTopic").value.trim(),
      audience: $("#noticeAudience").value.trim(),
      deadline: $("#noticeDeadline").value.trim(),
    };

    if (!payload.topic) {
      setStatus("noticeStatus", "请先填写通知事项。", false);
      return;
    }

    try {
      setBusy("#noticeButton", true);
      setStatus("noticeStatus", "正在生成通知初稿...", "pending");
      const data = await apiFetch("/notice/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      $("#noticeText").textContent = data.notice_text || "未返回通知文本。";
      $("#noticePrompt").textContent = data.llm_prompt || "未返回润色提示。";
      $("#noticeTemplateText").textContent = data.notice_type || "已生成";
      setStatus("noticeStatus", "生成完成。", true);
      setDemoStep(3, false);
    } catch (error) {
      setStatus("noticeStatus", getErrorMessage(error), false);
    } finally {
      setBusy("#noticeButton", false);
    }
  }

  async function askQuestion() {
    const question = $("#question").value.trim();
    if (!question) {
      setStatus("qaStatus", "请先输入学生问题。", false);
      return;
    }

    try {
      setBusy("#askButton", true);
      setStatus("qaStatus", "正在检索咨询资料...", "pending");
      const data = await apiFetch("/consult/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),
      });

      const isHit = data.status === "success" || data.retrieval_status === "hit";
      $("#answerText").textContent = data.answer || "未返回参考答案。";
      $("#consultPrompt").textContent = data.llm_prompt || "未返回咨询润色提示。";
      $("#qaModeText").textContent = data.handoff_required ? "建议转人工" : "资料命中";
      renderConsultSources(data);
      setStatus(
        "qaStatus",
        isHit ? "已生成参考答案，请核对引用来源。" : "未检索到足够匹配资料，建议转人工确认。",
        isHit ? true : "warn"
      );
      setDemoStep(4, false);
    } catch (error) {
      setStatus("qaStatus", getErrorMessage(error), false);
    } finally {
      setBusy("#askButton", false);
    }
  }

  async function loadFiles() {
    try {
      setBusy("#filesButton", true);
      setStatus("filesStatus", "正在读取文件列表...", "pending");
      const data = await apiFetch("/files");
      renderFiles(data.files || []);
      setStatus("filesStatus", `共 ${data.count || 0} 个文件，范围：${data.scope || "当前会话"}。`, true);
    } catch (error) {
      setStatus("filesStatus", getErrorMessage(error), false);
    } finally {
      setBusy("#filesButton", false);
    }
  }

  function renderMetrics(data) {
    const metrics = [
      ["毕业生总数", data.total_count],
      ["已落实人数", data.implemented_count],
      ["未落实人数", data.unimplemented_count],
      ["落实率", data.implementation_rate],
      ["学院数", data.college_count],
      ["学历层次数", data.degree_count],
      ["原始行数", data.original_rows],
      ["纳入统计", data.included_rows],
    ];

    $("#metrics").innerHTML = metrics
      .map(([label, value]) => (
        `<div class="metric"><b>${escapeHtml(displayValue(value))}</b><span>${escapeHtml(label)}</span></div>`
      ))
      .join("");
  }

  function renderDownloads(data) {
    const links = [
      data.download_url ? ["下载统计表", data.download_url, data.output_filename] : null,
      data.brief_download_url ? ["下载简报 Word", data.brief_download_url, data.brief_filename] : null,
    ].filter(Boolean);

    $("#downloadLinks").innerHTML = links
      .map(([label, href, filename]) => (
        `<a class="button button--secondary" href="${escapeAttribute(href)}" target="_blank" rel="noreferrer">${escapeHtml(label)}<span class="sr-only"> ${escapeHtml(filename || "")}</span></a>`
      ))
      .join("");
  }

  function renderBrief(data) {
    $("#briefText").textContent = data.brief_text || "未返回简报内容。";
    $("#llmPrompt").textContent = data.llm_brief_prompt || "未返回润色提示。";
    $("#briefTemplateText").textContent = data.brief_template || "已生成";
  }

  function renderBriefReview(data) {
    const summaryEl = $("#briefReviewSummary");
    const listEl = $("#briefReviewChecks");
    const pill = $("#briefReviewVerdictPill");
    if (!summaryEl || !listEl) return;

    const summary = data.brief_review_summary || null;
    const checks = Array.isArray(data.brief_quality_checks) ? data.brief_quality_checks : [];

    if (!summary && !checks.length) {
      summaryEl.className = "review-summary empty-state";
      summaryEl.textContent = "生成简报后，审核校验智能体会在这里逐一追溯关键数字、核对一致性并给出裁决。";
      listEl.innerHTML = "";
      if (pill) pill.textContent = "等待生成";
      return;
    }

    if (summary) {
      const needsRevision = Boolean(summary.needs_revision);
      if (pill) pill.textContent = needsRevision ? `需修订 ${displayValue(summary.failed)} 项` : "审核通过";
      summaryEl.className = `review-summary ${needsRevision ? "is-warn" : "is-pass"}`;
      summaryEl.innerHTML =
        `<div class="review-summary__verdict">${escapeHtml(summary.verdict || "审核校验智能体已完成核对。")}</div>` +
        `<div class="review-summary__stats">` +
        `<span>校验 <b>${escapeHtml(displayValue(summary.checked))}</b></span>` +
        `<span class="ok">通过 <b>${escapeHtml(displayValue(summary.passed))}</b></span>` +
        `<span class="bad">未过 <b>${escapeHtml(displayValue(summary.failed))}</b></span>` +
        `</div>`;
    } else {
      summaryEl.className = "review-summary";
      summaryEl.textContent = "审核校验智能体已逐项核对关键数字。";
      if (pill) pill.textContent = "已审核";
    }

    // 失败/警告项优先排在前面，凸显审核智能体发现的问题。
    const toneOf = (check) => {
      if (check.status === "pass") return "pass";
      return check.severity === "medium" ? "warn" : "fail";
    };
    const iconOf = (tone) => (tone === "pass" ? "✓" : tone === "warn" ? "!" : "✕");
    const weight = { fail: 0, warn: 1, pass: 2 };
    const sorted = checks
      .map((check) => ({ check, tone: toneOf(check) }))
      .sort((a, b) => weight[a.tone] - weight[b.tone]);

    listEl.className = "review-list";
    listEl.innerHTML = sorted
      .map(({ check, tone }) => {
        const traced = check.traced_value
          ? `<span class="review-item__traced">追溯：${escapeHtml(check.traced_value)}</span>`
          : "";
        return (
          `<div class="review-item ${tone}">
            <span class="review-item__icon" aria-hidden="true">${iconOf(tone)}</span>
            <div class="review-item__body">
              <strong>${escapeHtml(check.check || "校验")} · ${escapeHtml(check.target || "")}</strong>
              <span>${escapeHtml(check.message || "")}</span>
              ${traced}
            </div>
          </div>`
        );
      })
      .join("");
  }

  function renderQualityPreview(data) {
    const summary = data.quality_report_summary || {};
    const warnings = Array.isArray(data.warnings) ? data.warnings : [];
    const checks = Array.isArray(data.brief_quality_checks) ? data.brief_quality_checks : [];
    const issueTypes = Array.isArray(summary.top_issue_types) ? summary.top_issue_types : [];
    const items = [];

    items.push({
      title: `数据质量分：${displayValue(data.data_quality_score || summary.score || "待评估")}`,
      text: `问题 ${displayValue(summary.total_issues || 0)} 项，高风险 ${displayValue(summary.blocking_issues || 0)} 项，提醒 ${displayValue(summary.warning_issues || 0)} 项。`,
      tone: Number(summary.blocking_issues || 0) > 0 ? "high" : "pass",
    });

    // 异常检测：突出展示落实率异常等学院级问题（演示中的"抓异常"环节）。
    const abnormal = Array.isArray(data.abnormal_data) ? data.abnormal_data : [];
    abnormal.forEach((item) => {
      const dimension = item.dimension || item.metric || "异常项";
      const type = item.anomaly_type || "异常检测";
      const detail = [item.message, item.suggestion ? `建议：${item.suggestion}` : ""]
        .filter(Boolean)
        .join(" ");
      items.push({
        title: `异常检测 · ${dimension}（${type}）`,
        text: detail || "检测到异常，请人工复核。",
        tone: item.severity === "high" ? "high" : "warn",
      });
    });

    if (issueTypes.length) {
      items.push({
        title: "主要问题类型",
        text: issueTypes.join("、"),
        tone: "warn",
      });
    }

    warnings.slice(0, 5).forEach((warning) => {
      items.push({
        title: "数据提醒",
        text: typeof warning === "string" ? warning : JSON.stringify(warning),
        tone: "warn",
      });
    });

    checks.slice(0, 8).forEach((check) => {
      items.push({
        title: `${check.check || "简报校验"} · ${check.target || "未命名"}`,
        text: check.message || "无校验说明。",
        tone: check.status === "pass" ? "pass" : "fail",
      });
    });

    if (!items.length) {
      $("#qualityList").className = "empty-state";
      $("#qualityList").textContent = "未返回质量提醒。";
      return;
    }

    $("#qualityList").className = "quality-list";
    $("#qualityList").innerHTML = items
      .map((item) => (
        `<div class="quality-item ${escapeAttribute(item.tone)}">
          <strong>${escapeHtml(item.title)}</strong>
          <span>${escapeHtml(item.text)}</span>
        </div>`
      ))
      .join("");
  }

  function renderChartPreview(chartData) {
    const container = $("#chartDataPreview");
    if (!container) return;

    // 优先使用零依赖 SVG 图表模块渲染可视化看板。
    if (window.ZhifutongCharts && typeof window.ZhifutongCharts.renderEmploymentCharts === "function") {
      window.ZhifutongCharts.renderEmploymentCharts(container, chartData || {});
      return;
    }

    // 兜底：图表模块未加载时退回到精简数据表，保证功能可用。
    const chartNames = {
      overall: "总体落实概览",
      college_ranking: "学院落实率",
      degree_distribution: "学历分布",
      top_unimplemented: "未落实 Top N",
    };
    const groups = Object.entries(chartData || {}).filter(([, rows]) => Array.isArray(rows) && rows.length);
    if (!groups.length) {
      container.className = "empty-state";
      container.textContent = "未返回图表数据。";
      return;
    }

    container.className = "chart-list";
    container.innerHTML = groups
      .map(([name, rows]) => {
        const previewRows = rows.slice(0, 5);
        return (
          `<div class="chart-item">
            <strong>${escapeHtml(chartNames[name] || name)}</strong>
            <table class="chart-table">
              <thead><tr><th>分类</th><th>系列</th><th>数值</th></tr></thead>
              <tbody>
                ${previewRows.map((row) => (
                  `<tr>
                    <td>${escapeHtml(displayValue(row.category))}</td>
                    <td>${escapeHtml(displayValue(row.series))}</td>
                    <td>${escapeHtml(displayValue(row.value_display || row.value))}</td>
                  </tr>`
                )).join("")}
              </tbody>
            </table>
          </div>`
        );
      })
      .join("");
  }

  function renderConsultSources(data) {
    const sources = Array.isArray(data.citations) && data.citations.length
      ? data.citations
      : Array.isArray(data.sources_detail)
        ? data.sources_detail
        : [];

    if (!sources.length) {
      $("#citationList").className = "source-list empty-state";
      $("#citationList").textContent = "本次没有可展示的引用来源。";
      return;
    }

    $("#citationList").className = "source-list";
    $("#citationList").innerHTML = sources
      .map((source, index) => (
        `<div class="source-item">
          <strong>${index + 1}. ${escapeHtml(source.source_file || source.source || "未知资料")}</strong>
          <div class="source-meta">${escapeHtml(source.section_title || source.section || "未命名章节")} · 得分 ${escapeHtml(displayValue(source.score))}</div>
          <p>${escapeHtml(source.snippet || "未返回片段。")}</p>
        </div>`
      ))
      .join("");
  }

  function renderFiles(files) {
    if (!files.length) {
      $("#fileList").className = "file-list empty-state";
      $("#fileList").textContent = "当前会话暂无可下载文件。";
      return;
    }

    $("#fileList").className = "file-list";
    $("#fileList").innerHTML = files
      .map((file) => (
        `<div class="file-item">
          <strong><a href="${escapeAttribute(file.download_url)}" target="_blank" rel="noreferrer">${escapeHtml(file.filename || "未命名文件")}</a></strong>
          <div class="file-meta">${escapeHtml(displayValue(file.size_kb))} KB</div>
        </div>`
      ))
      .join("");
  }

  async function apiFetch(path, options) {
    const response = await fetch(buildApiUrl(path), options);
    const text = await response.text();
    const data = parseJson(text);

    if (!response.ok) {
      throw new Error(getResponseError(data, response.status));
    }

    return data;
  }

  function buildApiUrl(path) {
    const url = new URL(path, window.location.origin);
    const currentParams = new URLSearchParams(window.location.search);
    const apiToken = currentParams.get("api_token");
    if (apiToken && !url.searchParams.has("api_token")) {
      url.searchParams.set("api_token", apiToken);
    }
    return url.toString();
  }

  function parseJson(text) {
    if (!text) {
      return {};
    }

    try {
      return JSON.parse(text);
    } catch (error) {
      return { status: "error", message: text };
    }
  }

  function getResponseError(data, status) {
    if (data && typeof data.message === "string") {
      return data.message;
    }
    if (data && typeof data.detail === "string") {
      return data.detail;
    }
    return `请求失败（${status}）。`;
  }

  function setStatus(id, text, ok) {
    const element = document.getElementById(id);
    if (!element) {
      return;
    }

    element.textContent = text || "";
    element.className = "status";
    if (ok === true) {
      element.classList.add("ok");
    } else if (ok === false) {
      element.classList.add("error");
    } else if (ok === "warn") {
      element.classList.add("warn");
    }
  }

  function setBusy(selector, isBusy) {
    const button = $(selector);
    if (button) {
      button.disabled = Boolean(isBusy);
    }
  }

  function getErrorMessage(error) {
    return error && error.message ? error.message : "操作失败，请稍后重试。";
  }

  function displayValue(value) {
    if (value === null || value === undefined || value === "") {
      return "暂无";
    }
    return String(value);
  }

  function formatBytes(bytes) {
    if (!Number.isFinite(bytes)) {
      return "大小未知";
    }
    if (bytes < 1024) {
      return `${bytes} B`;
    }
    if (bytes < 1024 * 1024) {
      return `${(bytes / 1024).toFixed(1)} KB`;
    }
    return `${(bytes / 1024 / 1024).toFixed(2)} MB`;
  }

  function escapeHtml(value) {
    return displayValue(value)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#039;");
  }

  function escapeAttribute(value) {
    return escapeHtml(value).replaceAll("`", "&#096;");
  }
})();
