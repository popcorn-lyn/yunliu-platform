<script setup>
import { ref, computed, watch, onMounted, nextTick } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh, Download, InfoFilled } from '@element-plus/icons-vue'
import { listFiles, downloadFile, errMessage } from '../api'
import { demo, DEMO_STEPS } from '../demoStore'
import { scrollToDemoAnchor } from '../demoScroll'

const busy = ref(false)
const downloadBusy = ref('')
const loaded = ref(false)
const result = ref(null)

const SCOPE_LABELS = {
  current_session: '本次会话',
  resource_scope: '授权范围',
  historical: '历史全部',
}
const SCOPE_HELP = {
  current_session: '就业管理员默认只查看当前会话生成的成果文件。',
  resource_scope: '学院经办人只查看与自身资源范围匹配的成果文件。',
  historical: '已显式开启历史输出浏览，仅管理员可见。',
}

const files = computed(() => (result.value?.files || []).map((file) => ({
  ...file,
  display_name: file.display_name || file.filename,
  file_kind_label: file.file_kind_label || '生成文件',
  scope_summary: file.scope_summary || scope.value,
})))
const count = computed(() => result.value?.count ?? 0)
const scope = computed(() => {
  const s = result.value?.scope
  return SCOPE_LABELS[s] || s || '本次会话'
})
const scopeHelp = computed(() => SCOPE_HELP[result.value?.scope] || '文件列表会按当前登录角色、会话和资源范围过滤。')

async function refresh() {
  busy.value = true
  try {
    const data = await listFiles()
    if (data.status && data.status !== 'success') throw new Error(data.message || '读取失败。')
    result.value = data
    loaded.value = true
    ElMessage.success(`已读取文件列表，共 ${data.count ?? 0} 个文件。`)
    if (demo.active) {
      await nextTick()
      scrollToDemoAnchor('files-result')
    }
  } catch (e) {
    ElMessage.error(errMessage(e))
  } finally {
    busy.value = false
  }
}

async function downloadGenerated(row) {
  downloadBusy.value = row.download_url
  try {
    await downloadFile(row.download_url, row.filename || row.display_name || 'download')
  } catch (e) {
    ElMessage.error(errMessage(e, '下载失败，请检查权限或稍后重试。'))
  } finally {
    downloadBusy.value = ''
  }
}

// 一键演示：轮到文件步骤时，自动刷新文件列表。
let demoHandled = -1
function runDemoStep() {
  if (!demo.active || demo.signal === demoHandled) return
  const step = DEMO_STEPS[demo.step]
  if (!step || step.view !== 'files') return
  demoHandled = demo.signal
  refresh()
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
            <h2 class="section-title">生成文件管理</h2>
            <p class="section-sub">查看并下载本次会话生成的统计表与就业简报，文件按权限范围展示。</p>
          </div>
          <el-button type="primary" :icon="Refresh" :loading="busy" @click="refresh">刷新文件列表</el-button>
        </div>
      </template>

      <template v-if="loaded">
        <div class="scope-row" data-demo-anchor="files-result">
          <el-tag type="info" effect="plain">共 {{ count }} 个文件</el-tag>
          <el-tooltip :content="scopeHelp" placement="top">
            <el-tag class="scope-tag" type="success" effect="plain">
              范围：{{ scope }}
              <el-icon><InfoFilled /></el-icon>
            </el-tag>
          </el-tooltip>
        </div>

        <el-table v-if="files.length" :data="files" size="small" stripe :max-height="460">
          <el-table-column type="index" label="#" width="56" />
          <el-table-column label="文件" min-width="280" show-overflow-tooltip>
            <template #default="{ row }">
              <div class="file-cell">
                <span class="file-title">{{ row.display_name }}</span>
                <span class="file-meta">{{ row.file_kind_label }} · {{ row.filename }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="scope_summary" label="授权范围" min-width="220" show-overflow-tooltip />
          <el-table-column label="大小" width="130">
            <template #default="{ row }">{{ row.size_kb }} KB</template>
          </el-table-column>
          <el-table-column label="下载" width="120" align="center">
            <template #default="{ row }">
              <el-button
                :icon="Download"
                :loading="downloadBusy === row.download_url"
                type="primary"
                plain
                size="small"
                @click="downloadGenerated(row)"
              >下载</el-button>
            </template>
          </el-table-column>
        </el-table>

        <el-empty v-else description="当前范围暂无可下载文件，请先在「数据分析」中生成统计表或简报。" :image-size="80" />
      </template>

      <el-empty v-else description="点击右上角「刷新文件列表」以加载本次会话生成的文件。" :image-size="80" />
    </el-card>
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
.scope-row {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}
.scope-tag :deep(.el-icon) {
  margin-left: 4px;
  vertical-align: -2px;
}
.file-cell {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.file-title,
.file-meta {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.file-title {
  font-weight: 700;
  color: #1f2a44;
}
.file-meta {
  font-size: 12px;
  color: #64748b;
}
</style>
