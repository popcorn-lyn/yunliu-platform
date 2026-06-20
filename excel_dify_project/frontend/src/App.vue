<script setup>
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import {
  DataLine,
  Promotion,
  ChatDotRound,
  Folder,
  Collection,
  ArrowRight,
  ArrowLeft,
  VideoPlay,
  Close,
  Expand,
} from '@element-plus/icons-vue'
import AnalysisView from './views/AnalysisView.vue'
import NoticeView from './views/NoticeView.vue'
import ConsultView from './views/ConsultView.vue'
import FilesView from './views/FilesView.vue'
import KbView from './views/KbView.vue'
import { demo, DEMO_STEPS, startDemo, stopDemo, nextStep, prevStep } from './demoStore'
import { withApiToken } from './api'

const menus = [
  { key: 'analysis', label: '就业数据分析', icon: DataLine, comp: AnalysisView },
  { key: 'notice', label: '通知生成', icon: Promotion, comp: NoticeView },
  { key: 'consult', label: '学生咨询问答', icon: ChatDotRound, comp: ConsultView },
  { key: 'kb', label: '知识库管理', icon: Collection, comp: KbView },
  { key: 'files', label: '文件管理', icon: Folder, comp: FilesView },
]

const active = ref('analysis')
const current = computed(() => menus.find((m) => m.key === active.value)?.comp)
const currentLabel = computed(() => menus.find((m) => m.key === active.value)?.label)
const docsHref = computed(() => withApiToken('/docs'))

// 窄屏（≤768px）改用抽屉菜单：侧边栏隐藏，顶栏出现汉堡按钮。
const isNarrow = ref(false)
const drawerVisible = ref(false)
let mq = null
function syncNarrow(e) {
  isNarrow.value = e.matches
  if (!e.matches) drawerVisible.value = false // 回到桌面端时确保抽屉关闭
}
onMounted(() => {
  mq = window.matchMedia('(max-width: 768px)')
  syncNarrow(mq)
  mq.addEventListener('change', syncNarrow)
})
onUnmounted(() => {
  if (mq) mq.removeEventListener('change', syncNarrow)
})

function selectMenu(key) {
  active.value = key
  drawerVisible.value = false
}

// 演示模式：每次信号变化，自动切换到当前步骤对应的视图（各视图自行执行动作）。
watch(
  () => demo.signal,
  () => {
    if (demo.active) active.value = DEMO_STEPS[demo.step].view
  },
)
</script>

<template>
  <el-container class="app" :class="{ 'app--narrow': isNarrow }">
    <el-aside width="224px" class="app__aside">
      <div class="brand">
        <div class="brand__mark">智</div>
        <div class="brand__text">
          <strong>智服通</strong>
          <span>学生服务中心智能办公平台</span>
        </div>
      </div>
      <el-menu :default-active="active" class="app__menu" @select="selectMenu">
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
          <el-button
            v-if="isNarrow"
            class="app__hamburger"
            :icon="Expand"
            text
            aria-label="打开菜单"
            @click="drawerVisible = true"
          />
          <span class="app__crumb-root">工作台</span>
          <el-icon><ArrowRight /></el-icon>
          <span>{{ currentLabel }}</span>
        </div>
        <div class="app__actions">
          <el-button type="primary" :icon="VideoPlay" :disabled="demo.active" @click="startDemo">一键演示</el-button>
          <el-button link tag="a" :href="docsHref" target="_blank" rel="noreferrer">接口文档</el-button>
        </div>
      </el-header>

      <el-main class="app__main" :class="{ 'app__main--demo': demo.active }">
        <component :is="current" />
      </el-main>
    </el-container>

    <el-drawer
      v-model="drawerVisible"
      direction="ltr"
      size="240px"
      :with-header="false"
      class="app__drawer"
    >
      <div class="app__aside app__aside--drawer">
        <div class="brand">
          <div class="brand__mark">智</div>
          <div class="brand__text">
            <strong>智服通</strong>
            <span>学生服务中心智能办公平台</span>
          </div>
        </div>
        <el-menu :default-active="active" class="app__menu" @select="selectMenu">
          <el-menu-item v-for="m in menus" :key="m.key" :index="m.key">
            <el-icon><component :is="m.icon" /></el-icon>
            <span>{{ m.label }}</span>
          </el-menu-item>
        </el-menu>
        <div class="app__aside-foot">多智能体协作 · 数字可追溯 · 默认脱敏</div>
      </div>
    </el-drawer>

    <transition name="demobar">
      <div v-if="demo.active" class="demo-bar">
        <el-steps :active="demo.step" simple class="demo-bar__steps">
          <el-step v-for="(s, i) in DEMO_STEPS" :key="i" :title="s.title" />
        </el-steps>
        <div class="demo-bar__row">
          <div class="demo-bar__text">
            <strong>第 {{ demo.step + 1 }}/{{ DEMO_STEPS.length }} 步 · {{ DEMO_STEPS[demo.step].title }}</strong>
            <span>{{ DEMO_STEPS[demo.step].desc }}</span>
          </div>
          <div class="demo-bar__ctrl">
            <el-button :icon="ArrowLeft" :disabled="demo.step === 0" @click="prevStep">上一步</el-button>
            <el-button type="primary" :icon="ArrowRight" @click="nextStep">
              {{ demo.step === DEMO_STEPS.length - 1 ? '完成演示' : '下一步' }}
            </el-button>
            <el-button :icon="Close" circle title="退出演示" @click="stopDemo" />
          </div>
        </div>
      </div>
    </transition>
  </el-container>
</template>
