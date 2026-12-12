import { defineConfig } from '@playwright/test'
import { resolve } from 'node:path'
import { randomUUID } from 'node:crypto'

const baseURL = 'http://127.0.0.1:4173'
const api = 'http://127.0.0.1:8173'
export default defineConfig({
  testDir: 'tests',
  workers: 1,
  use: {baseURL, browserName:'chromium'},
  webServer: [
    {command:'uv run --locked --directory ../api uvicorn main:app --port 8173',
      url:api + '/today', env:{MEMORY_DATA:resolve('../data/e2e',randomUUID())}},
    {command:'npm run dev -- --port 4173 --strictPort', url:baseURL,
      env:{API_URL:api,VITE_OFFLINE:'1'}}
  ]
})
