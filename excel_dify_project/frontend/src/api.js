import axios from 'axios'

// 与后端同源；生产环境 SPA 挂在 /app，API 仍是 /excel、/notice 等绝对路径。
const http = axios.create({ timeout: 60000 })
const TOKEN_KEY = 'zhifutong_api_token'

export const SAMPLE_DATA_URL = '/sample-data/employment.xlsx'

export function getApiToken() {
  if (typeof window === 'undefined') return ''
  const queryToken = new URLSearchParams(window.location.search).get('api_token')
  if (queryToken) {
    try {
      window.sessionStorage.setItem(TOKEN_KEY, queryToken)
    } catch {
      // Ignore storage failures; the current URL token is still usable.
    }
    return queryToken
  }
  try {
    return window.sessionStorage.getItem(TOKEN_KEY) || window.localStorage.getItem(TOKEN_KEY) || ''
  } catch {
    return ''
  }
}

export function withApiToken(url) {
  const token = getApiToken()
  if (!token || typeof window === 'undefined') return url
  try {
    const target = new URL(url, window.location.origin)
    if (!target.searchParams.has('api_token')) target.searchParams.set('api_token', token)
    return target.toString()
  } catch {
    const separator = String(url).includes('?') ? '&' : '?'
    return `${url}${separator}api_token=${encodeURIComponent(token)}`
  }
}

function filenameFromDownload(url, fallbackName) {
  try {
    const target = new URL(url, window.location.origin)
    const name = decodeURIComponent(target.pathname.split('/').filter(Boolean).pop() || '')
    return name || fallbackName
  } catch {
    const name = String(url).split('/').filter(Boolean).pop() || ''
    return decodeURIComponent(name.split('?')[0] || fallbackName)
  }
}

function filenameFromDisposition(disposition) {
  if (!disposition) return ''
  const utf8Match = disposition.match(/filename\*=UTF-8''([^;]+)/i)
  if (utf8Match) return decodeURIComponent(utf8Match[1].trim().replace(/^"|"$/g, ''))
  const plainMatch = disposition.match(/filename="?([^";]+)"?/i)
  return plainMatch ? plainMatch[1].trim() : ''
}

export async function downloadFile(url, fallbackName = 'download') {
  const response = await http.get(url, { responseType: 'blob' })
  if (typeof window === 'undefined' || typeof document === 'undefined') return response.data
  const blobUrl = window.URL.createObjectURL(response.data)
  const link = document.createElement('a')
  link.href = blobUrl
  link.download =
    filenameFromDisposition(response.headers?.['content-disposition']) ||
    filenameFromDownload(url, fallbackName)
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.URL.revokeObjectURL(blobUrl)
  return response.data
}

http.interceptors.request.use((config) => {
  const token = getApiToken()
  if (!token) return config
  config.headers = config.headers || {}
  if (!config.headers.Authorization && !config.headers.authorization) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

export function errMessage(error, fallback = '请求失败，请稍后重试。') {
  return error?.response?.data?.message || error?.message || fallback
}

export async function fetchSampleFile() {
  const { data } = await http.get(SAMPLE_DATA_URL, { responseType: 'blob' })
  return new File([data], 'employment_sample.xlsx', {
    type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
  })
}

export async function analyzeExcel(file) {
  const form = new FormData()
  form.append('excel_file', file)
  const { data } = await http.post('/excel/analyze', form)
  return data
}

// 无状态简报复核：演示"数字被误改→审核校验智能体当场抓出不一致"。
export async function reviewBrief(briefText, expectedFragments) {
  const { data } = await http.post('/brief/review', {
    brief_text: briefText,
    expected_fragments: expectedFragments,
  })
  return data
}

// 按需 AI 润色（DeepSeek）：analyze/notice 保持秒回，润色由用户点击触发。
export async function polishBrief(prompt, expectedFragments) {
  const { data } = await http.post('/brief/polish', {
    prompt,
    expected_fragments: expectedFragments || [],
  })
  return data
}

export async function polishNotice(prompt) {
  const { data } = await http.post('/notice/polish', { prompt })
  return data
}

export async function generateNotice(payload) {
  const { data } = await http.post('/notice/generate', payload)
  return data
}

export async function askConsult(question) {
  const { data } = await http.post('/consult/ask', { question })
  return data
}

export async function listFiles() {
  const { data } = await http.get('/files')
  return data
}

// 工作人员导入知识库文件（需知识管理员/管理员角色；本地演示用角色头放行）。
export async function importConsultFile(file) {
  const form = new FormData()
  form.append('file', file)
  const { data } = await http.post('/consult/import', form, {
    headers: { 'X-Zhifutong-Role': 'consult_admin' },
  })
  return data
}

export async function demoStatus() {
  const { data } = await http.get('/demo/status')
  return data
}
