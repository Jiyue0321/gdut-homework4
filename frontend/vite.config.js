import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'

const proxy = { '/api': 'http://127.0.0.1:8000' }

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const gate = env['VITE_' + 'SITE_GATE'] ?? ''
  return {
    base: './',
    plugins: [vue()],
    define: { __BUILD_GATE__: JSON.stringify(gate) },
    server: { proxy },
    preview: { proxy },
  }
})
