<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh, Download } from '@element-plus/icons-vue'
import { listFiles, errMessage, withApiToken } from '../api'
import { demo, DEMO_STEPS } from '../demoStore'

const busy = ref(false)
const loaded = ref(false)
const result = ref(null)

const SCOPE_LABELS = {
  current_session: '本次会话',
  resource_scope: '授权范围',
  historical: '历史全部',
}

const files = computed(() => (result.value?.files || []).map((file) => ({
  ...file,
  download_url: file.download_url ? withApiToken(file.download_url) : file.download_url,
})))
const count = computed(() => result.value?.count ?? 0)
const scope = computed(() => {
  const s = result.value?.scope
  return SCOPE_LABELS[s] || s || '本次会话'
})

async function refresh() {
  busy.value = true
  try {
    const data = await listFiles()
    if (data.status && data.status !== 'success') throw new Error(data.message || '读取失败。')
    result.value = data
    loaded.value = true
    ElMessage.success(`已读取文件列表，共 ${data.count ?? 0} 个文件。`)
  } catch (e) {
    ElMessage.error(errMessage(e))
  } finally {
    busy.value = false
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
        <div class="scope-row">
          <el-tag type="info" effect="plain">共 {{ count }} 个文件</el-tag>
          <el-tag type="success" effect="plain">范围：{{ scope }}</el-tag>
        </div>

        <el-table v-if="files.length" :data="files" size="small" stripe :max-height="460">
          <el-table-column type="index" label="#" width="56" />
          <el-table-column prop="filename" label="文件名" min-width="240" show-overflow-tooltip />
          <el-table-column label="大小" width="130">
            <template #default="{ row }">{{ row.size_kb }} KB</template>
          </el-table-column>
          <el-table-column label="下载" width="120" align="center">
            <template #default="{ row }">
              <el-button
                :icon="Download"
                tag="a"
                :href="row.download_url"
                target="_blank"
                rel="noreferrer"
                type="primary"
                plain
                size="small"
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
</style>
