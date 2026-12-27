import { afterEach, expect, test, vi } from 'vitest'
import { readReturn } from './session'

afterEach(() => { vi.unstubAllEnvs(); vi.resetModules() })

test.each([
  ['#token=a.b-c_d', {token:'a.b-c_d'}],
  ['#signin=denied', {problem:'denied'}],
  ['#signin=failed', {problem:'failed'}],
  ['#signin=other', {}],
  ['#token=', {}],
  ['#token=<script>', {}],
  ['#map', {}],
  ['', {}]
])('reads the sign-in result %s', (hash,expected) => expect(readReturn(hash)).toEqual(expected))

test('local addresses stay the same', async () => {
  const {API,PUBLIC,photoUrl} = await import('./session')
  expect([API,PUBLIC,photoUrl(3),photoUrl(3,320)]).toEqual(['/api',false,'/api/memories/3/photo','/api/memories/3/photo'])
})

test('the public site uses the API address and small list photos', async () => {
  vi.stubEnv('VITE_API_URL','https://api.test/')
  vi.resetModules()
  const {API,PUBLIC,photoUrl} = await import('./session')
  expect([API,PUBLIC]).toEqual(['https://api.test',true])
  expect(photoUrl(3)).toBe('https://api.test/memories/3/photo')
  expect(photoUrl(3,320)).toBe('https://api.test/memories/3/photo/thumbnail/320')
})
