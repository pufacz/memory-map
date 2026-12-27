import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'

export default defineConfig({
  base: process.env.BASE_PATH || '/',
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    proxy: { '/api': {
      target: process.env.API_URL || 'http://127.0.0.1:8000',
      rewrite: path => path.slice(4)
    }}
  },
  test: { include: ['src/**/*.test.ts'] }
})
