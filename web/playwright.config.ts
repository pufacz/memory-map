import { defineConfig } from '@playwright/test'
import { resolve } from 'node:path'
import { randomUUID } from 'node:crypto'

const baseURL = 'http://127.0.0.1:4173'
const api = 'http://127.0.0.1:8173'
// The public site. Its tests answer the API requests themselves.
const site = 'http://127.0.0.1:4174'
export default defineConfig({
  testDir: 'tests',
  workers: 4,
  use: {browserName:'chromium'},
  projects: [
    // These share one database, so they run one after another.
    {name:'local', workers:1, testIgnore:'public/**', use:{baseURL}},
    {name:'public', fullyParallel:true, testMatch:'public/**/*.spec.ts', use:{baseURL:site}}
  ],
  webServer: [
    {command:'uv run --locked --directory ../api uvicorn main:app --port 8173',
      url:api + '/today', env:{MEMORY_DATA:resolve('../data/e2e',randomUUID())}},
    {command:'npm run dev -- --port 4173 --strictPort', url:baseURL,
      env:{API_URL:api,VITE_OFFLINE:'1'}},
    {command:'npm run dev -- --port 4174 --strictPort', url:site + '/memory-map/',
      env:{BASE_PATH:'/memory-map/',VITE_API_URL:'http://127.0.0.1:8174',VITE_OFFLINE:'1'}}
  ]
})
