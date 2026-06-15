// 夜间前端可视化自检：驱动 Chrome 打开 /app，按 MODE 操作并截图，收集运行时错误。
// MODE: sample(载入样例) | tamper(载入+模拟误改) | demo(一键演示+前进N步) | none
// 例：SHOOT_URL=http://127.0.0.1:8090/app/ SHOOT_MODE=demo SHOOT_DEMO_ADVANCE=1 node scripts/shoot.mjs
import puppeteer from 'puppeteer-core'

const CHROME = process.env.CHROME_PATH || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
const URL = process.env.SHOOT_URL || 'http://127.0.0.1:8090/app/'
const OUT = process.env.SHOOT_OUT || '/tmp/zhifutong_full.png'
const MODE = process.env.SHOOT_MODE || 'sample'
const DEMO_ADVANCE = Number(process.env.SHOOT_DEMO_ADVANCE || 0)

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const clickByText = (page, text, sel = 'button') =>
  page.evaluate(
    (t, s) => {
      const b = [...document.querySelectorAll(s)].find((x) => x.textContent.includes(t))
      if (b) {
        b.click()
        return true
      }
      return false
    },
    text,
    sel,
  )

const browser = await puppeteer.launch({
  executablePath: CHROME,
  headless: true,
  args: ['--no-sandbox', '--disable-gpu'],
})
try {
  const page = await browser.newPage()
  await page.setViewport({ width: 1440, height: 1000 })
  const errors = []
  page.on('pageerror', (e) => errors.push(String(e)))
  page.on('console', (m) => {
    if (m.type() === 'error') errors.push('console:' + m.text())
  })
  await page.goto(URL, { waitUntil: 'networkidle2', timeout: 30000 })

  let fullPage = true
  if (MODE === 'sample' || MODE === 'tamper') {
    await clickByText(page, '一键载入脱敏样例')
    await sleep(Number(process.env.SHOOT_WAIT || 4500))
  }
  if (MODE === 'tamper') {
    await clickByText(page, '模拟数字误改')
    await sleep(2500)
    await page.evaluate(() => {
      const t = [...document.querySelectorAll('.card-title')].find((x) => x.textContent.includes('简报审核'))
      if (t) t.scrollIntoView({ block: 'start' })
    })
    await sleep(500)
    fullPage = false
  }
  if (MODE === 'demo') {
    await clickByText(page, '一键演示')
    await sleep(3800)
    for (let i = 0; i < DEMO_ADVANCE; i++) {
      await clickByText(page, '下一步', '.demo-bar__ctrl button')
      await sleep(3200)
    }
    fullPage = false
  }
  if (process.env.SHOOT_SCROLL_TO) {
    await page.evaluate((t) => {
      const el = [...document.querySelectorAll('.card-title')].find((x) => x.textContent.includes(t))
      if (el) el.scrollIntoView({ block: 'start' })
    }, process.env.SHOOT_SCROLL_TO)
    await sleep(500)
    fullPage = false
  }
  if (process.env.SHOOT_DUMP === '1') {
    const info = await page.evaluate(() => ({
      warns: [...document.querySelectorAll('.warn-list li')].map((li) => li.textContent.trim()).slice(0, 4),
      tamperTip: document.querySelector('.tamper-tip') ? document.querySelector('.tamper-tip').textContent.trim() : null,
      failTags: [...document.querySelectorAll('.review-table .el-tag')].filter((t) => t.textContent.includes('未过')).length,
      followUps: [...document.querySelectorAll('.el-table__row')]
        .map((tr) => [...tr.querySelectorAll('.cell')].map((c) => c.textContent.trim()).join(' | '))
        .filter((s) => s.includes('学院'))
        .slice(0, 5),
    }))
    console.log('DUMP', JSON.stringify(info))
  }
  await page.screenshot({ path: OUT, fullPage })
  console.log('SHOT_OK', OUT, '| 运行时错误:', errors.length)
  if (errors.length) console.log(errors.slice(0, 6).join('\n'))
} finally {
  await browser.close()
}
