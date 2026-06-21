<script setup>
import { ref, reactive, computed, watch, onMounted, nextTick } from 'vue'
import { ElMessage } from 'element-plus'
import { Document, MagicStick } from '@element-plus/icons-vue'
import { generateNotice, polishNotice, errMessage } from '../api'
import { demo, DEMO_STEPS } from '../demoStore'
import { scrollToDemoAnchor } from '../demoScroll'

const NOTICE_TYPES = ['催报通知', '会议通知', '核查通知', '情况通报', '工作总结']

const busy = ref(false)
const result = ref(null)
const activeTab = ref('notice')
const noticePolish = ref(null)
const noticePolishing = ref(false)

async function doPolishNotice() {
  const d = result.value
  if (!d) return
  noticePolishing.value = true
  try {
    const data = await polishNotice(d.llm_prompt)
    if (data.status === 'unavailable' || !data.polished) {
      ElMessage.warning('AI 润色暂未启用或调用失败，已保留确定性初稿。')
      return
    }
    noticePolish.value = data
    ElMessage.success('AI 润色完成。')
  } catch (e) {
    ElMessage.error(errMessage(e))
  } finally {
    noticePolishing.value = false
  }
}

const form = reactive({
  notice_type: '催报通知',
  topic: '2026届毕业生就业去向数据报送',
  audience: '各学部、学院',
  deadline: '6月20日17:00前',
})

const metadata = computed(() => result.value?.notice_metadata || {})
const template = computed(() => result.value?.notice_template || null)

async function run() {
  if (!form.topic.trim()) {
    ElMessage.warning('请先填写通知事项。')
    return
  }
  busy.value = true
  try {
    const data = await generateNotice({
      notice_type: form.notice_type,
      topic: form.topic.trim(),
      audience: form.audience.trim(),
      deadline: form.deadline.trim(),
    })
    if (data.status !== 'success') throw new Error(data.message || '生成失败。')
    result.value = data
    noticePolish.value = null
    activeTab.value = 'notice'
    ElMessage.success('通知初稿已生成。')
    if (demo.active) {
      await nextTick()
      scrollToDemoAnchor('notice-result')
    }
  } catch (e) {
    ElMessage.error(errMessage(e))
  } finally {
    busy.value = false
  }
}

// 一键演示：轮到通知步骤时，套用核查通知模板并自动生成。
let demoHandled = -1
function runDemoStep() {
  if (!demo.active || demo.signal === demoHandled) return
  const step = DEMO_STEPS[demo.step]
  if (!step || step.view !== 'notice') return
  demoHandled = demo.signal
  form.notice_type = '核查通知'
  run()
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
            <h2 class="section-title">通知公文生成</h2>
            <p class="section-sub">按通知类型套用规范模板，确定性生成公文初稿，并输出可直接用于大模型润色的提示词。</p>
          </div>
          <el-tag v-if="result" type="info" effect="plain">{{ result.notice_type }}</el-tag>
        </div>
      </template>

      <el-form :model="form" label-width="92px" label-position="right" @submit.prevent>
        <el-row :gutter="16">
          <el-col :xs="24" :sm="12">
            <el-form-item label="通知类型">
              <el-select v-model="form.notice_type" placeholder="请选择通知类型" style="width: 100%">
                <el-option v-for="t in NOTICE_TYPES" :key="t" :label="t" :value="t" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="24" :sm="12">
            <el-form-item label="截止时限">
              <el-input v-model="form.deadline" placeholder="如：6月20日17:00前" clearable />
            </el-form-item>
          </el-col>
          <el-col :xs="24">
            <el-form-item label="通知事项">
              <el-input v-model="form.topic" placeholder="请填写本次通知的核心事项" clearable />
            </el-form-item>
          </el-col>
          <el-col :xs="24">
            <el-form-item label="发送对象">
              <el-input v-model="form.audience" placeholder="如：各学部、学院" clearable />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item>
          <el-button type="primary" :icon="Document" :loading="busy" @click="run">生成通知初稿</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card v-if="result" shadow="never" data-demo-anchor="notice-result">
      <template #header>
        <div class="card-head">
          <h3 class="card-title">通知初稿与润色提示</h3>
          <div class="tpl-tags">
            <el-tag v-if="template" type="success" effect="light">模板 {{ template.name }}</el-tag>
            <el-tag v-if="template" type="info" effect="plain">{{ template.id }}</el-tag>
            <el-tag v-if="template && template.fallback" type="warning" effect="light">类型已回退</el-tag>
          </div>
        </div>
      </template>

      <el-descriptions :column="2" border size="small" class="meta-desc">
        <el-descriptions-item label="通知类型">{{ result.notice_type }}</el-descriptions-item>
        <el-descriptions-item label="发送对象">{{ metadata.audience || '—' }}</el-descriptions-item>
        <el-descriptions-item label="通知事项">{{ metadata.topic || '—' }}</el-descriptions-item>
        <el-descriptions-item label="截止时限">{{ metadata.deadline || '—' }}</el-descriptions-item>
        <el-descriptions-item label="生成时间" :span="2">{{ metadata.generated_at || '—' }}</el-descriptions-item>
      </el-descriptions>

      <el-tabs v-model="activeTab" class="notice-tabs">
        <el-tab-pane name="polished">
          <template #label><el-icon class="tab-ico"><MagicStick /></el-icon>AI 润色稿</template>
          <div v-if="!noticePolish" class="polish-cta">
            <el-button type="primary" :icon="MagicStick" :loading="noticePolishing" @click="doPolishNotice">
              ✨ 生成 AI 润色稿（DeepSeek）
            </el-button>
            <p class="muted">点击后由 DeepSeek 润色公文文风；时间、对象、事项等关键信息不被改动。</p>
          </div>
          <pre v-else class="doc">{{ noticePolish.polished }}</pre>
        </el-tab-pane>
        <el-tab-pane label="通知初稿" name="notice">
          <pre class="doc">{{ result.notice_text || '未返回通知文本。' }}</pre>
        </el-tab-pane>
        <el-tab-pane name="prompt">
          <template #label><el-icon class="tab-ico"><MagicStick /></el-icon>大模型润色提示</template>
          <el-alert
            type="info"
            :closable="false"
            show-icon
            title="将下方提示词连同初稿一并交给大模型，即可获得更口语、更规范的成稿；敏感信息已做脱敏处理。"
            class="prompt-tip"
          />
          <pre class="doc">{{ result.llm_prompt || '未返回润色提示。' }}</pre>
        </el-tab-pane>
      </el-tabs>
    </el-card>

    <el-empty v-else description="填写上方表单并点击「生成通知初稿」，即可查看公文与润色提示。" :image-size="80" />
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
.tpl-tags {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.meta-desc {
  margin-bottom: 16px;
}
.notice-tabs {
  margin-top: 4px;
}
.tab-ico {
  margin-right: 4px;
  vertical-align: -2px;
}
.polish-cta {
  padding: 10px 0;
}
.polish-cta .muted {
  margin: 10px 0 0;
  font-size: 13px;
  color: var(--brand-muted);
}
.prompt-tip {
  margin-bottom: 12px;
}
.doc {
  white-space: pre-wrap;
  word-break: break-word;
  font-family: inherit;
  margin: 0;
  max-height: 420px;
  overflow: auto;
  line-height: 1.8;
  font-size: 14px;
}
</style>
