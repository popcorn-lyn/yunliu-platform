<script setup>
import { ref, computed, watch, onMounted, nextTick } from 'vue'
import { ElMessage } from 'element-plus'
import { UploadFilled, Download, MagicStick, RefreshLeft } from '@element-plus/icons-vue'
import { analyzeExcel, fetchSampleFile, reviewBrief, polishBrief, downloadFile, errMessage } from '../api'
import { demo, DEMO_STEPS } from '../demoStore'
import { scrollToDemoAnchor } from '../demoScroll'
import EChart from '../components/EChart.vue'

const busy = ref(false)
const selectedName = ref('')
const pickedFile = ref(null)
const result = ref(null)
const activeBriefTab = ref('brief')
// 上传/分析失败时常驻展示（替代一闪而过的 ElMessage.error），成功后清除。
const analysisError = ref('')

function num(v) {
  const n = Number(v)
  return Number.isFinite(n) ? n : 0
}

function onPick(uploadFile) {
  pickedFile.value = uploadFile.raw || null
  selectedName.value = uploadFile.name || ''
}

async function run(file) {
  if (!file) {
    ElMessage.warning('请先选择 Excel 文件或载入脱敏样例数据。')
    return
  }
  busy.value = true
  analysisError.value = ''
  try {
    const data = await analyzeExcel(file)
    if (data.status !== 'success') throw new Error(data.message || '生成失败。')
    result.value = data
    reviewOverride.value = null
    tamperInfo.value = null
    briefPolish.value = null
    // 分析后默认激活「AI 润色稿」tab，让润色入口一眼可见。
    activeBriefTab.value = 'polished'
    ElMessage.success(data.message || '分析完成。')
    if (demo.active) {
      await nextTick()
      scrollToDemoAnchor('analysis-results')
    }
  } catch (e) {
    analysisError.value = errMessage(e)
  } finally {
    busy.value = false
  }
}

function analyzePicked() {
  run(pickedFile.value)
}

async function loadSample() {
  busy.value = true
  analysisError.value = ''
  try {
    const file = await fetchSampleFile()
    pickedFile.value = file
    selectedName.value = '脱敏样例数据.xlsx'
  } catch (e) {
    analysisError.value = errMessage(e)
    busy.value = false
    return
  }
  await run(pickedFile.value)
}

// ===== 指标卡 =====
const metrics = computed(() => {
  const d = result.value
  if (!d) return []
  return [
    { label: '毕业生总数', value: d.total_count, suffix: '人' },
    { label: '已落实', value: d.implemented_count, suffix: '人', tone: 'green' },
    { label: '未落实', value: d.unimplemented_count, suffix: '人', tone: 'red' },
    { label: '去向落实率', value: d.implementation_rate, tone: 'blue' },
    { label: '学院数', value: d.college_count },
    { label: '学历层次', value: d.degree_count },
  ]
})

// 指标数字进场动效：从 0 滚动到目标值（支持整数与百分比，其它原样显示）。
const animatedMetrics = ref([])
function animateMetrics(list) {
  const targets = list.map((m) => {
    const s = String(m.value ?? '')
    const pct = s.match(/^([\d.]+)%$/)
    if (pct) return { type: 'pct', n: parseFloat(pct[1]) }
    if (/^\d+$/.test(s)) return { type: 'int', n: parseInt(s, 10) }
    return { type: 'raw', s }
  })
  const duration = 700
  const t0 = performance.now()
  const tick = (now) => {
    const p = Math.min(1, (now - t0) / duration)
    const e = 1 - Math.pow(1 - p, 3)
    animatedMetrics.value = targets.map((t) => {
      if (t.type === 'raw') return t.s
      if (t.type === 'pct') return `${(t.n * e).toFixed(2)}%`
      return String(Math.round(t.n * e))
    })
    if (p < 1) requestAnimationFrame(tick)
  }
  requestAnimationFrame(tick)
}
watch(metrics, (list) => {
  if (list.length) animateMetrics(list)
})

// ===== ECharts 看板 =====
const chart = computed(() => result.value?.chart_data || {})
const hasCharts = computed(() => {
  const c = chart.value
  return Boolean(
    c.overall?.length || c.college_ranking?.length || c.degree_distribution?.length || c.top_unimplemented?.length,
  )
})

function rateColor(v) {
  return v >= 85 ? '#147d52' : v >= 60 ? '#966200' : '#b42318'
}

const gaugeOption = computed(() => {
  const row = (chart.value.overall || []).find((r) => r.category === '去向落实率')
  const rate = row ? +(num(row.value) * 100).toFixed(2) : 0
  return {
    series: [
      {
        type: 'gauge',
        startAngle: 210,
        endAngle: -30,
        min: 0,
        max: 100,
        progress: { show: true, width: 16, itemStyle: { color: '#1e5bb8' } },
        axisLine: { lineStyle: { width: 16, color: [[1, '#e6ebf3']] } },
        pointer: { show: false },
        axisTick: { show: false },
        splitLine: { show: false },
        axisLabel: { show: false },
        anchor: { show: false },
        title: { show: false },
        detail: {
          valueAnimation: true,
          formatter: '{value}%',
          fontSize: 28,
          fontWeight: 'bolder',
          offsetCenter: [0, 0],
          color: '#1f2937',
        },
        data: [{ value: rate }],
      },
    ],
  }
})

const collegeOption = computed(() => {
  const items = (chart.value.college_ranking || []).map((r) => ({
    name: r.category,
    value: +(num(r.value) * 100).toFixed(2),
  }))
  return {
    grid: { left: 8, right: 56, top: 12, bottom: 8, containLabel: true },
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v) => `${v}%` },
    xAxis: { type: 'value', max: 100, axisLabel: { formatter: '{value}%' } },
    yAxis: { type: 'category', data: items.map((i) => i.name).reverse() },
    series: [
      {
        type: 'bar',
        barWidth: '54%',
        data: items.map((i) => ({ value: i.value, itemStyle: { color: rateColor(i.value) } })).reverse(),
        label: { show: true, position: 'right', formatter: '{c}%' },
      },
    ],
  }
})

const degreeOption = computed(() => {
  const rows = chart.value.degree_distribution || []
  return {
    tooltip: { trigger: 'item', formatter: '{b}：{c}人 ({d}%)' },
    legend: { bottom: 0, icon: 'circle' },
    color: ['#1e5bb8', '#147d52', '#966200', '#6d5bd0', '#0e7490', '#b42318'],
    series: [
      {
        type: 'pie',
        radius: ['42%', '68%'],
        center: ['50%', '44%'],
        data: rows.map((r) => ({ name: r.category, value: num(r.value) })),
        label: { formatter: '{b} {c}' },
      },
    ],
  }
})

const topOption = computed(() => {
  const items = (chart.value.top_unimplemented || []).map((r) => ({ name: r.category, value: num(r.value) }))
  return {
    grid: { left: 8, right: 40, top: 12, bottom: 8, containLabel: true },
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    xAxis: { type: 'value' },
    yAxis: { type: 'category', data: items.map((i) => i.name).reverse() },
    series: [
      {
        type: 'bar',
        barWidth: '54%',
        itemStyle: { color: '#b42318' },
        data: items.map((i) => i.value).reverse(),
        label: { show: true, position: 'right' },
      },
    ],
  }
})

// ===== 质量与异常 =====
const qualitySummary = computed(() => result.value?.quality_report_summary || {})
const abnormal = computed(() => result.value?.abnormal_data || [])
const warnings = computed(() => result.value?.warnings || [])

// 衍生：学院跟进清单 —— 由落实率排名 + 未落实 Top N + 异常检测派生出可执行催办建议。
const followUps = computed(() => {
  const ranking = chart.value.college_ranking || []
  const unimplMap = Object.fromEntries((chart.value.top_unimplemented || []).map((r) => [r.category, num(r.value)]))
  const highAbnormal = new Set((result.value?.abnormal_data || []).filter((a) => a.severity === 'high').map((a) => a.dimension))
  return ranking
    .map((r) => {
      const rate = num(r.value)
      const college = r.category
      const unimplemented = unimplMap[college] || 0
      let level
      let action
      if (highAbnormal.has(college) || rate < 0.6) {
        level = 'high'
        action = '优先联系学院核查未落实与未登记学生'
      } else if (rate < 0.85) {
        level = 'warn'
        action = '提醒学院加快推进重点学生'
      } else {
        level = 'pass'
        action = '进展良好，保持跟进'
      }
      return {
        college,
        rateDisplay: r.value_display || `${(rate * 100).toFixed(2)}%`,
        rate,
        unimplemented,
        level,
        action,
      }
    })
    .sort((a, b) => b.unimplemented - a.unimplemented || a.rate - b.rate)
})
const followUpTagType = (lvl) => (lvl === 'high' ? 'danger' : lvl === 'warn' ? 'warning' : 'success')
const followUpLabel = (lvl) => (lvl === 'high' ? '重点跟进' : lvl === 'warn' ? '需关注' : '良好')

// 衍生：数据速读 —— 由统计结果确定性生成一句话执行摘要（不调用 LLM）。
const insight = computed(() => {
  const d = result.value
  if (!d) return ''
  const parts = [`本批共 ${d.total_count} 名毕业生，去向落实率 ${d.implementation_rate}，未落实 ${d.unimplemented_count} 人`]
  const worst = followUps.value.find((f) => f.level === 'high')
  if (worst) parts.push(`${worst.college}落实率 ${worst.rateDisplay}，需重点跟进`)
  const high = Number(qualitySummary.value.blocking_issues || 0)
  if (high > 0) parts.push(`数据体检发现 ${high} 项高风险，建议复核后再报送`)
  return parts.join('；') + '。'
})

// ===== 简报审核 =====
// 演示"数字误改→审核拦截"：reviewOverride 非空时优先展示复核结果。
const reviewOverride = ref(null)
const tamperInfo = ref(null)
const reviewing = ref(false)
const review = computed(
  () => reviewOverride.value?.brief_review_summary || result.value?.brief_review_summary || null,
)
const checks = computed(
  () => reviewOverride.value?.brief_quality_checks || result.value?.brief_quality_checks || [],
)

async function simulateTamper() {
  const d = result.value
  if (!d) return
  const frags = d.brief_expected_fragments || []
  const brief = d.brief_text || ''
  // 优先选在简报中"唯一出现"的可追溯片段，避免一处替换影响多处、展示更直观。
  const candidates = frags.filter((f) => f.fragment && brief.includes(f.fragment))
  const occurrences = (s) => brief.split(s).length - 1
  const target = candidates.find((f) => occurrences(f.fragment) === 1) || candidates[0]
  if (!target) {
    ElMessage.warning('未找到可演示的可追溯数字。')
    return
  }
  const tamperedFrag = target.fragment.replace(/\d+/, (m) => String(Number(m) + 1))
  const tamperedBrief = brief.replace(target.fragment, tamperedFrag)
  reviewing.value = true
  try {
    const res = await reviewBrief(tamperedBrief, frags)
    reviewOverride.value = res
    tamperInfo.value = { from: target.fragment, to: tamperedFrag }
    ElMessage.warning(`已模拟将「${target.fragment}」误改为「${tamperedFrag}」，看审核智能体如何拦截。`)
    if (demo.active) {
      await nextTick()
      scrollToDemoAnchor('brief-review')
    }
  } catch (e) {
    ElMessage.error(errMessage(e))
  } finally {
    reviewing.value = false
  }
}

function restoreBrief() {
  reviewOverride.value = null
  tamperInfo.value = null
  ElMessage.success('已恢复原始简报，审核恢复通过。')
}

// 一键演示：轮到本视图的步骤时自动执行（载入样例 / 模拟误改）。
let demoHandled = -1
function runDemoStep() {
  if (!demo.active || demo.signal === demoHandled) return
  const step = DEMO_STEPS[demo.step]
  if (!step || step.view !== 'analysis') return
  demoHandled = demo.signal
  if (step.action === 'loadSample') loadSample()
  else if (step.action === 'tamper') simulateTamper()
}
watch(() => demo.signal, runDemoStep)
onMounted(runDemoStep)
function checkTagType(row) {
  if (row.status === 'pass') return 'success'
  return row.severity === 'medium' ? 'warning' : 'danger'
}
function checkStatusText(row) {
  if (row.status === 'pass') return '通过'
  return row.severity === 'medium' ? '提醒' : '未过'
}

// 按需 AI 润色：briefPolish = /brief/polish 结果 {polished, review}
const briefPolish = ref(null)
const briefPolishing = ref(false)
const downloadBusy = ref('')
const briefPolishedReview = computed(() => briefPolish.value?.review || null)

async function doPolishBrief() {
  const d = result.value
  if (!d) return
  briefPolishing.value = true
  try {
    const data = await polishBrief(d.llm_brief_prompt, d.brief_expected_fragments)
    if (data.status === 'unavailable' || !data.polished) {
      ElMessage.warning('AI 润色暂未启用或调用失败，已保留确定性初稿。')
      return
    }
    briefPolish.value = data
    ElMessage.success('AI 润色完成，审核校验智能体已核对关键数字。')
  } catch (e) {
    ElMessage.error(errMessage(e))
  } finally {
    briefPolishing.value = false
  }
}

const downloads = computed(() => {
  const d = result.value
  if (!d) return []
  const list = []
  if (d.download_url) list.push({ label: '下载统计表 Excel', href: d.download_url, filename: d.output_filename })
  if (d.brief_download_url) list.push({ label: '下载就业简报 Word', href: d.brief_download_url, filename: d.brief_filename })
  return list
})

async function downloadGenerated(item) {
  downloadBusy.value = item.href
  try {
    await downloadFile(item.href, item.filename || item.label)
  } catch (e) {
    ElMessage.error(errMessage(e, '下载失败，请检查权限或稍后重试。'))
  } finally {
    downloadBusy.value = ''
  }
}
</script>

<template>
  <div class="grid-cards">
    <el-card shadow="never">
      <template #header>
        <div class="card-head">
          <div>
            <h2 class="section-title">就业数据分析与简报生成</h2>
            <p class="section-sub">上传脱敏就业 Excel，系统做确定性统计，并生成可视化看板、数据质量体检与简报审核裁决。</p>
          </div>
          <el-tag v-if="selectedName" type="info" effect="plain">{{ selectedName }}</el-tag>
        </div>
      </template>
      <div class="upload-row">
        <el-button
          type="primary"
          size="large"
          :icon="MagicStick"
          :loading="busy"
          class="sample-btn"
          @click="loadSample"
        >一键载入脱敏样例数据</el-button>
        <el-upload :auto-upload="false" :show-file-list="false" accept=".xlsx,.xls" :on-change="onPick">
          <el-button :icon="UploadFilled">选择 Excel 文件</el-button>
        </el-upload>
        <el-button :loading="busy" @click="analyzePicked">开始分析</el-button>
      </div>

      <!-- 首屏引导：让新用户一眼知道先点哪个按钮。 -->
      <p v-if="!result && !busy && !analysisError" class="upload-guide">
        <el-icon class="upload-guide__ico"><MagicStick /></el-icon>
        第一次使用？点上方<b>「一键载入脱敏样例数据」</b>，约 1 秒生成完整看板；也可选择自己的就业 Excel 上传后点「开始分析」。
      </p>

      <!-- 上传/分析失败：常驻、可关闭的错误提示（替代一闪而过的 ElMessage）。 -->
      <el-alert
        v-if="analysisError"
        type="error"
        show-icon
        class="analysis-error"
        :title="analysisError"
        @close="analysisError = ''"
      />

      <!-- 分析耗时期间的反馈：骨架屏 + 文案，替换静默等待。 -->
      <div v-if="busy" class="analysis-loading">
        <el-alert
          type="info"
          :closable="false"
          show-icon
          title="正在统计并生成可视化看板，请稍候…"
          class="analysis-loading__hint"
        />
        <el-skeleton :rows="5" animated />
      </div>
    </el-card>

    <template v-if="result && !busy">
      <el-row :gutter="16" data-demo-anchor="analysis-results">
        <el-col v-for="(m, i) in metrics" :key="m.label" :xs="12" :sm="8" :md="4">
          <el-card shadow="never" class="metric-card">
            <div class="metric-card__value" :class="m.tone ? 'is-' + m.tone : ''">
              {{ animatedMetrics[i] ?? m.value }}<small v-if="m.suffix">{{ m.suffix }}</small>
            </div>
            <div class="metric-card__label">{{ m.label }}</div>
          </el-card>
        </el-col>
      </el-row>

      <el-alert v-if="insight" type="info" :closable="false" show-icon class="insight">
        <template #title><b class="insight__tag">数据速读</b>{{ insight }}</template>
      </el-alert>

      <el-card v-if="hasCharts" shadow="never">
        <template #header><h3 class="card-title">就业可视化看板</h3></template>
        <el-row :gutter="16">
          <el-col :xs="24" :md="6">
            <div class="chart-box"><div class="chart-box__t">总体去向落实率</div><EChart :option="gaugeOption" height="220px" /></div>
          </el-col>
          <el-col v-if="chart.college_ranking?.length" :xs="24" :md="10">
            <div class="chart-box"><div class="chart-box__t">学院落实率排名</div><EChart :option="collegeOption" height="220px" /></div>
          </el-col>
          <el-col v-if="chart.degree_distribution?.length" :xs="24" :md="8">
            <div class="chart-box"><div class="chart-box__t">学历分布</div><EChart :option="degreeOption" height="220px" /></div>
          </el-col>
          <el-col v-if="chart.top_unimplemented?.length" :xs="24">
            <div class="chart-box"><div class="chart-box__t">未落实人数 Top N</div><EChart :option="topOption" height="200px" /></div>
          </el-col>
        </el-row>
      </el-card>

      <el-card shadow="never">
        <template #header><h3 class="card-title">数据质量与异常检测</h3></template>
        <div class="quality-head">
          <div class="score">
            <div class="score__v">{{ result.data_quality_score ?? qualitySummary.score ?? '—' }}</div>
            <div class="score__l">数据质量分</div>
          </div>
          <div class="quality-tags">
            <el-tag type="info" effect="plain">问题 {{ qualitySummary.total_issues ?? 0 }} 项</el-tag>
            <el-tag type="danger" effect="plain">高风险 {{ qualitySummary.blocking_issues ?? 0 }} 项</el-tag>
            <el-tag type="warning" effect="plain">提醒 {{ qualitySummary.warning_issues ?? 0 }} 项</el-tag>
          </div>
        </div>

        <template v-if="abnormal.length">
          <el-divider content-position="left">异常检测</el-divider>
          <el-alert
            v-for="(a, i) in abnormal"
            :key="i"
            :type="a.severity === 'high' ? 'error' : 'warning'"
            :closable="false"
            show-icon
            class="abnormal-alert"
            :title="`${a.dimension} · ${a.anomaly_type}`"
          >
            <div>{{ a.message }}</div>
            <div v-if="a.suggestion" class="muted">建议：{{ a.suggestion }}</div>
          </el-alert>
        </template>

        <template v-if="warnings.length">
          <el-divider content-position="left">质量提醒</el-divider>
          <ul class="warn-list">
            <li v-for="(w, i) in warnings" :key="(w && w.code) || i">{{ (w && w.message) || w }}</li>
          </ul>
        </template>

        <el-empty v-if="!abnormal.length && !warnings.length" description="未发现需要提醒的质量问题。" :image-size="60" />
      </el-card>

      <el-card v-if="followUps.length" shadow="never">
        <template #header>
          <div class="card-head">
            <h3 class="card-title">学院跟进清单 · 催办建议</h3>
            <span class="muted">按未落实人数与落实率自动排序，指导逐院跟进</span>
          </div>
        </template>
        <el-table :data="followUps" size="small" stripe :max-height="360">
          <el-table-column type="index" label="#" width="50" />
          <el-table-column prop="college" label="学院" min-width="150" show-overflow-tooltip />
          <el-table-column prop="rateDisplay" label="去向落实率" width="112" align="right" />
          <el-table-column prop="unimplemented" label="未落实人数" width="108" align="right" />
          <el-table-column label="状态" width="96">
            <template #default="{ row }">
              <el-tag :type="followUpTagType(row.level)" size="small" effect="light">{{ followUpLabel(row.level) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="action" label="建议动作" min-width="220" show-overflow-tooltip />
        </el-table>
      </el-card>

      <el-card shadow="never" data-demo-anchor="brief-review">
        <template #header>
          <div class="card-head">
            <h3 class="card-title">简报审核 · 审核校验智能体</h3>
            <div class="review-actions">
              <el-tag :type="review && review.needs_revision ? 'warning' : 'success'" effect="dark">
                {{ review ? (review.needs_revision ? `需修订 ${review.failed} 项` : '审核通过') : '—' }}
              </el-tag>
              <el-button v-if="!tamperInfo" size="small" :icon="MagicStick" :loading="reviewing" @click="simulateTamper">
                模拟数字误改
              </el-button>
              <el-button v-else size="small" type="primary" plain :icon="RefreshLeft" @click="restoreBrief">
                恢复原稿
              </el-button>
            </div>
          </div>
        </template>
        <el-alert
          v-if="tamperInfo"
          type="info"
          :closable="false"
          show-icon
          class="tamper-tip"
          :title="`演示：已将简报中「${tamperInfo.from}」误改为「${tamperInfo.to}」 — 审核校验智能体即时拦截 ↓`"
        />
        <el-alert
          v-if="review"
          :type="review.needs_revision ? 'warning' : 'success'"
          :closable="false"
          show-icon
          :title="review.verdict"
          class="review-verdict"
        />
        <div v-if="review" class="review-stats">
          <span>校验 <b>{{ review.checked }}</b></span>
          <span class="ok">通过 <b>{{ review.passed }}</b></span>
          <span class="bad">未过 <b>{{ review.failed }}</b></span>
        </div>
        <el-table :data="checks" size="small" class="review-table" :max-height="320" stripe>
          <el-table-column prop="check" label="校验项" width="120" />
          <el-table-column prop="target" label="对象" width="130" show-overflow-tooltip />
          <el-table-column label="状态" width="84">
            <template #default="{ row }">
              <el-tag :type="checkTagType(row)" size="small" effect="light">{{ checkStatusText(row) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="message" label="说明" min-width="170" show-overflow-tooltip />
          <el-table-column label="数字追溯" min-width="200">
            <template #default="{ row }">
              <span v-if="row.traced_value" class="traced">{{ row.traced_value }}</span>
              <span v-else class="muted">—</span>
            </template>
          </el-table-column>
        </el-table>
      </el-card>

      <el-card shadow="never">
        <template #header>
          <div class="card-head">
            <div class="title-with-tag">
              <h3 class="card-title">就业简报</h3>
              <el-tag
                v-if="briefPolishedReview"
                :type="briefPolishedReview.needs_revision ? 'warning' : 'success'"
                size="small"
                effect="light"
              >{{ briefPolishedReview.needs_revision ? 'AI润色·待复核' : 'AI润色·数字已核对' }}</el-tag>
            </div>
            <div class="dl-row">
              <el-button
                v-for="d in downloads"
                :key="d.href"
                :icon="Download"
                :loading="downloadBusy === d.href"
                type="primary"
                plain
                size="small"
                @click="downloadGenerated(d)"
              >{{ d.label }}</el-button>
            </div>
          </div>
        </template>
        <el-tabs v-model="activeBriefTab">
          <el-tab-pane name="polished">
            <template #label><el-icon class="tab-ico"><MagicStick /></el-icon>AI 润色稿</template>
            <!-- 润色约需 10 秒：briefPolishing 期间用提示 + 骨架屏替换静默等待。 -->
            <div v-if="briefPolishing" class="polish-loading">
              <el-alert
                type="info"
                :closable="false"
                show-icon
                title="DeepSeek 正在润色，约需 10 秒…审核校验智能体随后会核对关键数字。"
                class="polish-loading__hint"
              />
              <el-skeleton :rows="6" animated />
            </div>
            <div v-else-if="!briefPolish" class="polish-cta">
              <el-button type="primary" :icon="MagicStick" :loading="briefPolishing" @click="doPolishBrief">
                ✨ 生成 AI 润色稿（DeepSeek）
              </el-button>
              <p class="muted">点击后由 DeepSeek 润色文风；审核校验智能体随即核对关键数字未被改动。</p>
            </div>
            <template v-else>
              <el-alert
                v-if="briefPolishedReview"
                :type="briefPolishedReview.needs_revision ? 'warning' : 'success'"
                :closable="false"
                show-icon
                class="tamper-tip"
                :title="`审核校验智能体已复核 AI 润色稿：${briefPolishedReview.verdict || '关键数字一致'}`"
              />
              <pre class="doc">{{ briefPolish.polished }}</pre>
            </template>
          </el-tab-pane>
          <el-tab-pane label="简报初稿" name="brief">
            <pre class="doc">{{ result.brief_text || '未返回简报内容。' }}</pre>
          </el-tab-pane>
          <el-tab-pane label="大模型润色提示" name="prompt">
            <pre class="doc">{{ result.llm_brief_prompt || '未返回润色提示。' }}</pre>
          </el-tab-pane>
        </el-tabs>
      </el-card>
    </template>
  </div>
</template>

<style scoped>
.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.title-with-tag {
  display: flex;
  align-items: center;
  gap: 10px;
}
.polish-cta {
  padding: 10px 0;
}
.polish-cta .muted {
  margin: 10px 0 0;
  font-size: 13px;
}
.card-title {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
}
.insight :deep(.el-alert__title) {
  font-size: 13.5px;
  line-height: 1.7;
}
.insight__tag {
  display: inline-block;
  margin-right: 8px;
  padding: 1px 8px;
  border-radius: 4px;
  background: var(--brand-blue);
  color: #fff;
  font-size: 12px;
  font-weight: 700;
}
.upload-row {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: center;
}
.sample-btn {
  font-weight: 700;
}
.upload-guide {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 14px 0 0;
  font-size: 13px;
  color: var(--brand-muted);
}
.upload-guide b {
  color: var(--brand-blue);
}
.upload-guide__ico {
  color: var(--brand-blue);
  font-size: 15px;
  flex: none;
}
.analysis-error {
  margin-top: 14px;
}
.analysis-loading {
  margin-top: 16px;
}
.analysis-loading__hint,
.polish-loading__hint {
  margin-bottom: 16px;
}
.polish-loading {
  padding: 4px 0;
}
.metric-card {
  text-align: center;
}
.metric-card__value {
  font-size: 26px;
  font-weight: 800;
  color: var(--brand-ink);
  line-height: 1.2;
}
.metric-card__value small {
  font-size: 13px;
  font-weight: 600;
  margin-left: 2px;
  color: var(--brand-muted);
}
.metric-card__value.is-green {
  color: var(--brand-green);
}
.metric-card__value.is-red {
  color: var(--brand-red);
}
.metric-card__value.is-blue {
  color: var(--brand-blue);
}
.metric-card__label {
  margin-top: 4px;
  color: var(--brand-muted);
  font-size: 13px;
}
.chart-box {
  border: 1px solid #eef1f6;
  border-radius: 10px;
  padding: 12px;
  margin-bottom: 16px;
}
.chart-box__t {
  font-weight: 600;
  font-size: 13px;
  margin-bottom: 4px;
}
.quality-head {
  display: flex;
  align-items: center;
  gap: 28px;
  flex-wrap: wrap;
}
.score__v {
  font-size: 30px;
  font-weight: 800;
  color: var(--brand-blue);
  line-height: 1.1;
}
.score__l {
  color: var(--brand-muted);
  font-size: 13px;
}
.quality-tags {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.abnormal-alert {
  margin-bottom: 10px;
}
.warn-list {
  margin: 0;
  padding-left: 18px;
  color: var(--brand-ink);
}
.warn-list li {
  margin: 4px 0;
}
.review-verdict {
  margin-bottom: 12px;
}
.review-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.tamper-tip {
  margin-bottom: 12px;
}
.review-stats {
  display: flex;
  gap: 22px;
  margin-bottom: 12px;
  font-size: 14px;
  color: var(--brand-muted);
}
.review-stats b {
  font-size: 17px;
  color: var(--brand-ink);
}
.review-stats .ok b {
  color: var(--brand-green);
}
.review-stats .bad b {
  color: var(--brand-red);
}
.traced {
  font-family: Consolas, Monaco, monospace;
  font-size: 12px;
  color: var(--brand-blue);
  background: #eaf2ff;
  padding: 2px 6px;
  border-radius: 4px;
}
.doc {
  white-space: pre-wrap;
  word-break: break-word;
  font-family: inherit;
  margin: 0;
  max-height: 360px;
  overflow: auto;
  line-height: 1.7;
  font-size: 14px;
}
</style>
