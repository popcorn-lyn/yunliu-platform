/**
 * 智服通就业可视化图表模块（零依赖，纯 SVG / HTML）。
 *
 * 设计目标：
 * - 不引入任何第三方库，离线可用，适合比赛现场无网络环境。
 * - 配色直接复用 styles.css 的 CSS 变量（--green/--amber/--red 等），与工作台视觉一致。
 * - 输入为 /excel/analyze 返回的 chart_data 结构：
 *     { overall:[], college_ranking:[], degree_distribution:[], top_unimplemented:[] }
 *   每条记录为 { category, series, value, value_display, sort_order }。
 *
 * 对外暴露：window.ZhifutongCharts.renderEmploymentCharts(container, chartData)
 */
(function () {
  "use strict";

  const DEGREE_PALETTE = [
    "var(--blue)",
    "var(--green)",
    "var(--amber)",
    "#6d5bd0",
    "#0e7490",
    "var(--red)",
  ];

  function esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function num(value) {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : 0;
  }

  function arr(value) {
    return Array.isArray(value) ? value : [];
  }

  function clamp01(value) {
    return Math.max(0, Math.min(1, num(value)));
  }

  function rateColor(rate) {
    const value = num(rate);
    if (value >= 0.85) return "var(--green)";
    if (value >= 0.6) return "var(--amber)";
    return "var(--red)";
  }

  function display(row, fallback) {
    if (row && row.value_display != null && row.value_display !== "") {
      return String(row.value_display);
    }
    return fallback != null ? String(fallback) : "";
  }

  /**
   * 甜甜圈图：segments=[{label, value, color, display}]。
   * value 用于弧长计算，display 用于图例展示。
   */
  function donut(segments, centerValue, centerLabel) {
    const radius = 46;
    const center = 60;
    const stroke = 16;
    const circumference = 2 * Math.PI * radius;
    const total = segments.reduce((sum, seg) => sum + Math.max(0, num(seg.value)), 0) || 1;

    let offset = 0;
    const arcs = segments
      .map((seg) => {
        const value = Math.max(0, num(seg.value));
        const length = (value / total) * circumference;
        const dash = `${length.toFixed(2)} ${(circumference - length).toFixed(2)}`;
        const arc =
          `<circle class="donut__seg" cx="${center}" cy="${center}" r="${radius}" fill="none" ` +
          `stroke="${seg.color}" stroke-width="${stroke}" stroke-linecap="butt" ` +
          `stroke-dasharray="${dash}" stroke-dashoffset="${(-offset).toFixed(2)}"></circle>`;
        offset += length;
        return arc;
      })
      .join("");

    return (
      `<svg class="donut" viewBox="0 0 120 120" role="img" ` +
      `aria-label="${esc(centerLabel)} ${esc(centerValue)}">` +
      `<g transform="rotate(-90 ${center} ${center})">` +
      `<circle cx="${center}" cy="${center}" r="${radius}" fill="none" ` +
      `stroke="var(--surface-soft)" stroke-width="${stroke}"></circle>` +
      arcs +
      `</g>` +
      `<text class="donut__value" x="60" y="59" text-anchor="middle">${esc(centerValue)}</text>` +
      `<text class="donut__label" x="60" y="74" text-anchor="middle">${esc(centerLabel)}</text>` +
      `</svg>`
    );
  }

  function legend(segments) {
    const items = segments
      .map(
        (seg) =>
          `<span class="chart-legend__item">` +
          `<i style="background:${seg.color}"></i>` +
          `<span class="chart-legend__name">${esc(seg.label)}</span>` +
          `<b>${esc(seg.display != null ? seg.display : seg.value)}</b>` +
          `</span>`
      )
      .join("");
    return `<div class="chart-legend">${items}</div>`;
  }

  function donutTile(title, segments, centerValue, centerLabel, stats) {
    const statBlock = stats
      ? `<div class="chart-stats">` +
        stats
          .map(
            ([label, value]) =>
              `<div><b>${esc(value)}</b><span>${esc(label)}</span></div>`
          )
          .join("") +
        `</div>`
      : "";
    return (
      `<figure class="chart-tile" role="group" aria-label="${esc(title)}">` +
      `<figcaption class="chart-tile__title">${esc(title)}</figcaption>` +
      `<div class="chart-tile__body">${donut(segments, centerValue, centerLabel)}${legend(segments)}</div>` +
      statBlock +
      `</figure>`
    );
  }

  /** 横向条形图：items=[{label, ratio(0-1), display, color}]。 */
  function barTile(title, items, note) {
    const rows = items
      .map(
        (item) =>
          `<div class="bar-row">` +
          `<span class="bar-row__label" title="${esc(item.label)}">${esc(item.label)}</span>` +
          `<span class="bar-row__track">` +
          `<span class="bar-row__fill" style="width:${(clamp01(item.ratio) * 100).toFixed(1)}%;background:${item.color}"></span>` +
          `</span>` +
          `<span class="bar-row__value">${esc(item.display)}</span>` +
          `</div>`
      )
      .join("");
    return (
      `<figure class="chart-tile" role="group" aria-label="${esc(title)}">` +
      `<figcaption class="chart-tile__title">${esc(title)}</figcaption>` +
      `<div class="bar-list">${rows}</div>` +
      (note ? `<p class="chart-note">${esc(note)}</p>` : "") +
      `</figure>`
    );
  }

  function overallTile(rows) {
    const find = (category) => rows.find((row) => row.category === category) || {};
    const totalRow = find("毕业生总数");
    const doneRow = find("去向落实人数");
    const undoneRow = find("未落实人数");
    const rateRow = find("去向落实率");

    const total = num(totalRow.value);
    const done = num(doneRow.value);
    const undone = num(undoneRow.value);
    const rateText =
      display(rateRow, "") || `${((total ? done / total : 0) * 100).toFixed(2)}%`;

    const segments = [
      { label: "已落实", value: done, color: "var(--green)", display: display(doneRow, done) },
      { label: "未落实", value: undone, color: "var(--red)", display: display(undoneRow, undone) },
    ];
    const stats = [
      ["毕业生", display(totalRow, total)],
      ["已落实", display(doneRow, done)],
      ["未落实", display(undoneRow, undone)],
    ];
    return donutTile("总体去向落实概览", segments, rateText, "去向落实率", stats);
  }

  function collegeRankingTile(rows) {
    const items = rows.map((row) => {
      const rate = num(row.value);
      return {
        label: row.category,
        ratio: clamp01(rate),
        display: display(row, `${(rate * 100).toFixed(2)}%`),
        color: rateColor(rate),
      };
    });
    return barTile("学院落实率排名", items, "绿 ≥85% · 琥珀 ≥60% · 红 <60%");
  }

  function degreeTile(rows) {
    const segments = rows.map((row, index) => ({
      label: row.category,
      value: num(row.value),
      color: DEGREE_PALETTE[index % DEGREE_PALETTE.length],
      display: display(row, num(row.value)),
    }));
    const total = segments.reduce((sum, seg) => sum + num(seg.value), 0);
    return donutTile("学历分布", segments, String(Math.round(total)), "毕业生总数", null);
  }

  function topUnimplementedTile(rows) {
    const maxValue = Math.max(1, ...rows.map((row) => num(row.value)));
    const items = rows.map((row) => {
      const value = num(row.value);
      return {
        label: row.category,
        ratio: value / maxValue,
        display: display(row, value),
        color: "var(--red)",
      };
    });
    return barTile("未落实人数 Top N", items, "需重点跟进与催办的学院");
  }

  function renderEmploymentCharts(container, chartData) {
    if (!container) return;
    const data = chartData || {};
    const tiles = [];

    const overall = arr(data.overall);
    if (overall.length) tiles.push(overallTile(overall));

    const colleges = arr(data.college_ranking);
    if (colleges.length) tiles.push(collegeRankingTile(colleges));

    const degrees = arr(data.degree_distribution);
    if (degrees.length) tiles.push(degreeTile(degrees));

    const top = arr(data.top_unimplemented);
    if (top.length) tiles.push(topUnimplementedTile(top));

    if (!tiles.length) {
      container.className = "empty-state";
      container.textContent = "未返回图表数据。";
      return;
    }

    container.className = "chart-grid";
    container.innerHTML = tiles.join("");
  }

  window.ZhifutongCharts = { renderEmploymentCharts, donut, barTile, donutTile };
})();
