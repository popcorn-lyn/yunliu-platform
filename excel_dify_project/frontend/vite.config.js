import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 智服通前端（Vue3 + Element Plus + ECharts）
// - 生产：构建到 dist/，由 FastAPI 挂载在 /app 路径下，与后端 API 同源。
// - 开发：vite dev server 把业务接口代理到本地 FastAPI(127.0.0.1:8010)。
const apiPaths = ['/excel', '/notice', '/consult', '/files', '/download', '/sample-data', '/demo', '/api', '/audit']

export default defineConfig({
  plugins: [vue()],
  base: '/app/',
  build: {
    outDir: 'dist',
    emptyOutDir: true,
  },
  server: {
    port: 5173,
    proxy: Object.fromEntries(
      apiPaths.map((p) => [p, { target: 'http://127.0.0.1:8010', changeOrigin: true }])
    ),
  },
})
