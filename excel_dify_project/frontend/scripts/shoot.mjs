// 夜间前端可视化自检：驱动 Chrome 打开 /app，载入样例，全页截图并收集运行时错误。
// 用法：SHOOT_URL=http://127.0.0.1:8090/app/ node scripts/shoot.mjs
import puppeteer from 'puppeteer-core'

const CHROME = process.env.CHROME_PATH || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
const URL = process.env.SHOOT_URL || 'http://127.0.0.1:8090/app/'
const OUT = process.env.SHOOT_OUT || '/tmp/zhifutong_full.png'
const click = process.env.SHOOT_NOCLICK !== '1'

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
  if (click) {
    await page.evaluate(() => {
      const b = [...document.querySelectorAll('button')].find((x) => x.textContent.includes('一键载入脱敏样例'))
      if (b) b.click()
    })
    await new Promise((r) => setTimeout(r, 4500))
  }
  if (process.env.SHOOT_DUMP === '1') {
    const info = await page.evaluate(() => ({
      warns: [...document.querySelectorAll('.warn-list li')].map((li) => li.textContent.trim()).slice(0, 4),
    }))
    console.log('WARN_TEXTS', JSON.stringify(info.warns))
  }
  const tamper = process.env.SHOOT_TAMPER === '1'
  if (tamper) {
    await page.evaluate(() => {
      const b = [...document.querySelectorAll('button')].find((x) => x.textContent.includes('模拟数字误改'))
      if (b) b.click()
    })
    await new Promise((r) => setTimeout(r, 2500))
    await page.evaluate(() => {
      const t = [...document.querySelectorAll('.card-title')].find((x) => x.textContent.includes('简报审核'))
      if (t) t.scrollIntoView({ block: 'start' })
    })
    await new Promise((r) => setTimeout(r, 500))
  }
  await page.screenshot({ path: OUT, fullPage: !tamper })
  console.log('SHOT_OK', OUT, '| 运行时错误:', errors.length)
  if (errors.length) console.log(errors.slice(0, 6).join('\n'))
} finally {
  await browser.close()
}
