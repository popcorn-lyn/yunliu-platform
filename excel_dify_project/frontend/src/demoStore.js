import { reactive } from 'vue'

// 一键演示模式编排：各视图监听 demo.signal，在轮到自己的步骤时自动执行动作。
export const DEMO_STEPS = [
  {
    view: 'analysis',
    title: '上传与统计',
    desc: '载入脱敏样例，后端确定性统计 + 可视化看板即时生成。',
    action: 'loadSample',
  },
  {
    view: 'analysis',
    title: '双智能体审核',
    desc: '模拟简报中一个数字被误改，审核校验智能体当场标红拦截、判定需修订。',
    action: 'tamper',
  },
  {
    view: 'notice',
    title: '公文通知',
    desc: '按模板确定性生成核查通知初稿，关键时间与对象不被大模型改动。',
    action: 'notice',
  },
  {
    view: 'consult',
    title: '咨询问答',
    desc: '基于知识库检索作答，并给出可核对的引用来源；未命中转人工。',
    action: 'consult',
  },
  {
    view: 'files',
    title: '成果归档',
    desc: '本次会话生成的统计表与就业简报可在此下载。',
    action: 'files',
  },
]

export const demo = reactive({
  active: false,
  step: 0,
  signal: 0, // 自增触发器，视图监听它来执行当前步骤动作
})

function fire() {
  demo.signal += 1
}

export function startDemo() {
  demo.active = true
  demo.step = 0
  fire()
}

export function stopDemo() {
  demo.active = false
}

export function gotoStep(index) {
  if (index < 0 || index >= DEMO_STEPS.length) return
  demo.step = index
  fire()
}

export function nextStep() {
  if (demo.step >= DEMO_STEPS.length - 1) {
    stopDemo()
    return
  }
  gotoStep(demo.step + 1)
}

export function prevStep() {
  gotoStep(demo.step - 1)
}

export function currentStep() {
  return DEMO_STEPS[demo.step]
}
