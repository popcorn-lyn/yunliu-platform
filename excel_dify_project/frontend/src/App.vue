<script setup>
import { ref, computed } from 'vue'
import { DataLine, Promotion, ChatDotRound, Folder, ArrowRight } from '@element-plus/icons-vue'
import AnalysisView from './views/AnalysisView.vue'
import NoticeView from './views/NoticeView.vue'
import ConsultView from './views/ConsultView.vue'
import FilesView from './views/FilesView.vue'

const menus = [
  { key: 'analysis', label: '就业数据分析', icon: DataLine, comp: AnalysisView },
  { key: 'notice', label: '通知生成', icon: Promotion, comp: NoticeView },
  { key: 'consult', label: '学生咨询问答', icon: ChatDotRound, comp: ConsultView },
  { key: 'files', label: '文件管理', icon: Folder, comp: FilesView },
]

const active = ref('analysis')
const current = computed(() => menus.find((m) => m.key === active.value)?.comp)
const currentLabel = computed(() => menus.find((m) => m.key === active.value)?.label)
</script>

<template>
  <el-container class="app">
    <el-aside width="224px" class="app__aside">
      <div class="brand">
        <div class="brand__mark">智</div>
        <div class="brand__text">
          <strong>智服通</strong>
          <span>学生服务中心智能办公平台</span>
        </div>
      </div>
      <el-menu :default-active="active" class="app__menu" @select="(key) => (active = key)">
        <el-menu-item v-for="m in menus" :key="m.key" :index="m.key">
          <el-icon><component :is="m.icon" /></el-icon>
          <span>{{ m.label }}</span>
        </el-menu-item>
      </el-menu>
      <div class="app__aside-foot">多智能体协作 · 数字可追溯 · 默认脱敏</div>
    </el-aside>

    <el-container>
      <el-header class="app__header">
        <div class="app__crumb">
          <span class="app__crumb-root">工作台</span>
          <el-icon><ArrowRight /></el-icon>
          <span>{{ currentLabel }}</span>
        </div>
        <div class="app__actions">
          <el-button link tag="a" href="/docs" target="_blank" rel="noreferrer">接口文档</el-button>
        </div>
      </el-header>

      <el-main class="app__main">
        <component :is="current" />
      </el-main>
    </el-container>
  </el-container>
</template>
