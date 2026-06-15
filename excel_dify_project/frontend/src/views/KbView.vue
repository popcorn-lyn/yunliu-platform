<script setup>
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { UploadFilled } from '@element-plus/icons-vue'
import { importConsultFile, errMessage } from '../api'

const busy = ref(false)
const lastResult = ref(null)
const history = ref([])

function onPick(uploadFile) {
  doImport(uploadFile.raw)
}

async function doImport(file) {
  if (!file) return
  busy.value = true
  try {
    const data = await importConsultFile(file)
    if (data.status && data.status !== 'success') throw new Error(data.message || '导入失败。')
    lastResult.value = data
    history.value.unshift({
      filename: data.filename,
      chunk_count: data.chunk_count,
      at: new Date().toLocaleString('zh-CN'),
    })
    ElMessage.success(`已导入「${data.filename}」，知识库共 ${data.chunk_count} 个知识块。`)
  } catch (e) {
    ElMessage.error(errMessage(e))
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="grid-cards">
    <el-card shadow="never">
      <template #header>
        <h2 class="section-title">知识库管理</h2>
      </template>
      <p class="section-sub kb-intro">
        工作人员可上传办事指南 / 政策文件（docx / pdf / txt / md），导入后自动并入咨询知识库并重新分块，「学生咨询问答」即可检索到新内容——便于自行维护本地最新文件库。
      </p>
      <el-upload
        drag
        :auto-upload="false"
        :show-file-list="false"
        accept=".docx,.pdf,.txt,.md,.markdown"
        :on-change="onPick"
        :disabled="busy"
      >
        <el-icon class="kb-upload-ico"><UploadFilled /></el-icon>
        <div class="el-upload__text">将文件拖到此处，或<em>点击上传</em></div>
        <template #tip>
          <div class="el-upload__tip">支持 docx / pdf / txt / md，单个文件不超过上传上限。</div>
        </template>
      </el-upload>
      <el-alert
        v-if="lastResult"
        type="success"
        :closable="false"
        show-icon
        class="kb-result"
        :title="`已导入「${lastResult.filename}」，当前知识库共 ${lastResult.chunk_count} 个知识块。`"
      />
    </el-card>

    <el-card v-if="history.length" shadow="never">
      <template #header><h3 class="card-title">本次会话导入记录</h3></template>
      <el-table :data="history" size="small" stripe>
        <el-table-column type="index" label="#" width="50" />
        <el-table-column prop="filename" label="文件名" min-width="220" show-overflow-tooltip />
        <el-table-column prop="chunk_count" label="知识块数" width="110" align="right" />
        <el-table-column prop="at" label="导入时间" width="190" />
      </el-table>
    </el-card>
  </div>
</template>

<style scoped>
.card-title {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
}
.kb-intro {
  margin: 0 0 14px;
}
.kb-upload-ico {
  font-size: 44px;
  color: var(--brand-blue);
  margin-bottom: 8px;
}
.kb-result {
  margin-top: 14px;
}
</style>
