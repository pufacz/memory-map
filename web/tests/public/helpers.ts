import { readFileSync } from 'node:fs'
import type { Page, Request } from '@playwright/test'

type Entry = Record<string,unknown> & {id:number; title:string; has_photo:boolean}
export const API = 'http://127.0.0.1:8174'
const cors = {'access-control-allow-origin':'http://127.0.0.1:4174','access-control-allow-headers':'authorization,content-type','access-control-allow-methods':'GET,POST,DELETE'}

/** Answers every API request. No API server runs in these tests. */
export async function fakeApi(page: Page) {
  const entry = {date:'2025-05-17',notes:'Made up.',latitude:52.24,longitude:21.02,tags:['sea']}
  const state = {
    entries: [{...entry,id:2,title:'Harbour',has_photo:true},{...entry,id:1,title:'Old stairs',has_photo:false,latitude:-33.85,longitude:151.21}] as Entry[],
    delay: 0,
    fail: undefined as {status:number; detail:string} | undefined,
    requests: [] as Request[]
  }
  await page.route(API + '/**', async route => {
    const request = route.request(), path = new URL(request.url()).pathname, method = request.method()
    if (method === 'OPTIONS') return route.fulfill({status:200,headers:cors})
    state.requests.push(request)
    if (path.includes('/photo') && method === 'GET') return route.fulfill({headers:cors,contentType:'image/jpeg',body:readFileSync('../data/fixtures/london.jpg')})
    if (path === '/memories' && method === 'GET' && state.delay) await new Promise(done => setTimeout(done,state.delay))
    if (state.fail) return route.fulfill({status:state.fail.status,headers:cors,json:{detail:state.fail.detail}})
    if (path === '/today') return route.fulfill({headers:cors,json:{date:'2025-05-20'}})
    const id = Number(path.split('/')[2])
    if (method === 'DELETE') {
      state.entries = state.entries.filter(e => e.id !== id)
      return route.fulfill({status:204,headers:cors})
    }
    if (method === 'POST' && id) {
      const found = state.entries.find(e => e.id === id)!
      if (path.endsWith('/photo')) {
        found.has_photo = true
        return route.fulfill({status:201,headers:cors,json:found})
      }
      Object.assign(found,request.postDataJSON())
      return route.fulfill({status:200,headers:cors,json:found})
    }
    if (method === 'POST') {
      const made = {...request.postDataJSON(),id:3,has_photo:false}
      state.entries.push(made)
      return route.fulfill({status:201,headers:cors,json:made})
    }
    return route.fulfill({headers:cors,json:state.entries})
  })
  return state
}
