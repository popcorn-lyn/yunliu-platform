<script setup>
import { ref, computed, watch, onMounted, nextTick } from 'vue'
import { ElMessage } from 'element-plus'
import { Search, MagicStick } from '@element-plus/icons-vue'
import { askConsult, errMessage } from '../api'
import { demo, DEMO_STEPS } from '../demoStore'
import { scrollToDemoAnchor } from '../demoScroll'

const QUICK_QUESTIONS = [
  { label: '网签流程', text: '毕业生网签就业协议的完整流程是怎样的？' },
  { label: '空白三方', text: '可以领取空白三方协议吗？需要满足什么条件？' },
  { label: '档案修改', text: '就业信息或档案去向填错了要怎么修改？' },
  { label: '解约问题', text: '已经网签后想解约改签，应该如何办理？' },
]

const busy = ref(false)
const question = ref('')
const result = ref(null)

const isHit = computed(() => {
  const d = result.value
  if (!d) return false
  return d.status === 'success' || d.retrieval_status === 'hit'
})
const handoff = computed(() => Boolean(result.value?.handoff_required))

// 引用来源：优先 citations，否则回退 sources_detail
const sources = computed(() => {
  const d = result.value
  if (!d) return []
  if (Array.isArray(d.citations) && d.citations.length) return d.citations
  if (Array.isArray(d.sources_detail) && d.sources_detail.length) return d.sources_detail
  return []
})

const aiAnswered = computed(() => Boolean(result.value?.answer_llm))
const answerText = computed(() => result.value?.answer_llm || result.value?.answer || '')
const retrievalModeLabel = computed(() => {
  const m = result.value?.retrieval_mode
  return m === 'hybrid' ? '混合检索' : m === 'vector' ? '向量检索' : m === 'keyword' ? '关键词检索' : ''
})

function pick(text) {
  question.value = text
  run()
}

async function run() {
  const q = question.value.trim()
  if (!q) {
    ElMessage.warning('请先输入学生问题。')
    return
  }
  busy.value = true
  try {
    const data = await askConsult(q)
    result.value = data
    const hit = data.status === 'success' || data.retrieval_status === 'hit'
    if (hit) {
      ElMessage.success('已生成参考答案，请核对引用来源。')
    } else {
      ElMessage.warning('未检索到足够匹配资料，建议转人工确认。')
    }
    if (demo.active) {
      await nextTick()
      scrollToDemoAnchor('consult-result')
    }
  } catch (e) {
    ElMessage.error(errMessage(e))
  } finally {
    busy.value = false
  }
}

// 一键演示：轮到咨询步骤时，自动检索第一个常见问题。
let demoHandled = -1
function runDemoStep() {
  if (!demo.active || demo.signal === demoHandled) return
  const step = DEMO_STEPS[demo.step]
  if (!step || step.view !== 'consult') return
  demoHandled = demo.signal
  pick(QUICK_QUESTIONS[0].text)
}
watch(() => demo.signal, runDemoStep)
onMounted(runDemoStep)
</script>

<template>
  <div class="grid-cards">
    <el-card shadow="never">
      <template #header>
        <div class="card-head">
          <div>
            <h2 class="section-title">学生咨询问答</h2>
            <p class="section-sub">基于现有业务资料检索作答，给出可核对的引用来源；未命中或涉及个案时引导转人工。</p>
          </div>
          <el-tag v-if="result" :type="isHit ? 'success' : 'warning'" effect="dark">
            {{ isHit ? '资料命中' : '建议转人工' }}
          </el-tag>
        </div>
      </template>

      <div class="quick-row">
        <span class="quick-label">常见问题：</span>
        <el-button
          v-for="q in QUICK_QUESTIONS"
          :key="q.label"
          size="small"
          round
          :disabled="busy"
          @click="pick(q.text)"
        >{{ q.label }}</el-button>
      </div>

      <el-input
        v-model="question"
        type="textarea"
        :rows="4"
        placeholder="请输入学生的咨询问题，例如：网签后想改签要怎么办理？"
        maxlength="500"
        show-word-limit
        class="q-input"
      />
      <div class="ask-row">
        <el-button type="primary" :icon="Search" :loading="busy" @click="run">
          {{ busy ? '检索中…' : '检索并作答' }}
        </el-button>
      </div>
    </el-card>

    <!-- 作答耗时较长（约 10 秒）：busy 期间用提示卡 + 骨架屏替换空态，给出明确反馈。 -->
    <el-card v-if="busy" shadow="never" class="loading-card">
      <el-alert
        type="info"
        :closable="false"
        show-icon
        title="AI 正在检索资料并作答，约需 10 秒，请稍候…"
        class="loading-hint"
      />
      <el-skeleton :rows="6" animated />
    </el-card>

    <template v-if="!busy && result">
      <el-alert
        v-if="handoff"
        type="warning"
        :closable="false"
        show-icon
        title="建议转人工处理"
        description="当前问题未命中足够匹配的资料或涉及个案权限，请转学生文化中心220室或相关负责老师进一步核实后再答复。"
        class="handoff-alert"
      />

      <el-card shadow="never" data-demo-anchor="consult-result">
        <template #header>
          <div class="card-head">
            <h3 class="card-title">{{ aiAnswered ? 'AI 智能答复' : '参考答案' }}</h3>
            <div class="ans-tags">
              <el-tag v-if="aiAnswered" type="primary" size="small" effect="dark">DeepSeek 生成</el-tag>
              <el-tag v-if="retrievalModeLabel" type="info" size="small" effect="plain">{{ retrievalModeLabel }}</el-tag>
            </div>
          </div>
        </template>
        <pre class="doc">{{ answerText || '未返回参考答案。' }}</pre>
        <p class="muted answer-note">
          回答由系统基于检索到的业务资料生成，仅供参考；请以学校就业网当前页面和学生服务大厅最新要求为准。
        </p>
      </el-card>

      <el-card shadow="never">
        <template #header>
          <div class="card-head">
            <h3 class="card-title">引用来源</h3>
            <el-tag v-if="sources.length" type="info" effect="plain">命中 {{ sources.length }} 条</el-tag>
          </div>
        </template>

        <template v-if="sources.length">
          <el-card
            v-for="(s, i) in sources"
            :key="s.chunk_id || i"
            shadow="never"
            class="source-card"
          >
            <div class="source-card__head">
              <strong class="source-card__title">{{ i + 1 }}. {{ s.source_file || s.source || '未知资料' }}</strong>
              <el-tag size="small" effect="light" type="success">得分 {{ s.score ?? '—' }}</el-tag>
            </div>
            <div class="source-card__section muted">章节：{{ s.section_title || s.section || '未命名章节' }}</div>
            <pre class="doc source-card__snippet">{{ s.snippet || '未返回命中片段。' }}</pre>
          </el-card>
        </template>

        <el-empty
          v-else
          description="本次没有可展示的引用来源，建议补充对应办事指南或转人工确认。"
          :image-size="70"
        />
      </el-card>

      <el-card shadow="never">
        <template #header>
          <h3 class="card-title"><el-icon class="tab-ico"><MagicStick /></el-icon>大模型润色提示</h3>
        </template>
        <pre class="doc">{{ result.llm_prompt || '未返回咨询润色提示。' }}</pre>
      </el-card>
    </template>

    <el-empty
      v-else-if="!busy && !result"
      description="点击上方常见问题或输入问题后检索，即可查看参考答案与引用来源。"
      :image-size="80"
    />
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
.card-title {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
}
.ans-tags {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.quick-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
}
.quick-label {
  color: var(--brand-muted);
  font-size: 13px;
}
.q-input {
  margin-bottom: 12px;
}
.ask-row {
  display: flex;
  gap: 12px;
}
.handoff-alert {
  margin-bottom: 4px;
}
.loading-hint {
  margin-bottom: 16px;
}
.answer-note {
  margin: 12px 0 0;
  font-size: 13px;
}
.source-card {
  border: 1px solid #eef1f6;
  margin-bottom: 12px;
}
.source-card:last-child {
  margin-bottom: 0;
}
.source-card__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.source-card__title {
  color: var(--brand-ink);
  font-size: 14px;
}
.source-card__section {
  margin: 6px 0;
  font-size: 13px;
}
.tab-ico {
  margin-right: 4px;
  vertical-align: -2px;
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
.source-card__snippet {
  max-height: 220px;
  background: #f8fafc;
  border-radius: 8px;
  padding: 10px 12px;
  font-size: 13px;
  line-height: 1.6;
}
</style>
