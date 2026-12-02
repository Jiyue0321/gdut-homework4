import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

const proxy = { '/api': 'http://127.0.0.1:8000' }

export default defineConfig({
  base: './',
  plugins: [vue()],
  server: { proxy },
  preview: { proxy },
})
