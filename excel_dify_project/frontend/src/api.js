import axios from 'axios'

// 与后端同源；生产环境 SPA 挂在 /app，API 仍是 /excel、/notice 等绝对路径。
const http = axios.create({ timeout: 60000 })

export const SAMPLE_DATA_URL = '/sample-data/employment.xlsx'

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

export async function demoStatus() {
  const { data } = await http.get('/demo/status')
  return data
}
