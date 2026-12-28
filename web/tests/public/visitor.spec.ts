import { expect,test } from '@playwright/test'
import { API,fakeApi } from './helpers'

test('a visitor can look at everything and change nothing', async ({page}) => {
  const state = await fakeApi(page)
  await page.goto('/memory-map/')
  await expect(page.locator('.row')).toHaveCount(2)
  await expect(page.locator('.pin')).toHaveCount(2)
  await expect(page.locator('.row img')).toHaveAttribute('src',API+'/memories/2/photo/thumbnail/320')
  await expect(page.getByRole('button',{name:'Pin map centre'})).toHaveCount(0)
  await expect(page.getByRole('button',{name:'My location'})).toHaveCount(0)
  await expect(page.getByText('Click anywhere on the map')).toHaveCount(0)
  await page.locator('.map').click({position:{x:60,y:60}})
  await expect(page.getByRole('heading',{name:'My memories'})).toBeVisible()
  for (const name of ['Old stairs','Harbour']) {
    await page.locator('.row',{hasText:name}).click()
    await expect(page.getByRole('heading',{name})).toBeVisible()
    await expect(page.locator('form')).toHaveCount(0)
    await expect(page.getByRole('button',{name:'Delete'})).toHaveCount(0)
    await expect(page.getByRole('button',{name:'Edit',exact:true})).toHaveCount(0)
    if (name === 'Harbour') await expect(page.locator('article img')).toHaveAttribute('src',API+'/memories/2/photo')
    await page.getByText('All memories',{exact:false}).click()
  }
  expect(state.requests.every(r => r.method() === 'GET' && !r.headers().authorization)).toBe(true)
  await expect(page.getByRole('link',{name:'Owner sign-in'})).toHaveAttribute('href',API+'/auth/login')
})

test('the map starts with the whole world and moves closer to a chosen entry', async ({page}) => {
  await fakeApi(page)
  await page.goto('/memory-map/')
  const pins = page.locator('.pin')
  await expect(pins).toHaveCount(2)
  for (const pin of await pins.all()) await expect(pin).toBeInViewport()
  await page.locator('.row',{hasText:'Old stairs'}).click()
  await expect(page.locator('.pin.active')).toBeInViewport()
  await expect(page.locator('.pin:not(.active)')).not.toBeInViewport()
})

test('a slow start shows a waking message until the entries arrive', async ({page}) => {
  const state = await fakeApi(page)
  state.delay = 3500
  await page.goto('/memory-map/')
  await expect(page.getByText('Waking up the demo. This can take up to a minute.')).toBeVisible()
  await expect(page.locator('.row')).toHaveCount(2)
  await expect(page.getByText('Waking up the demo')).toHaveCount(0)
})

test('a fast start never shows the waking message', async ({page}) => {
  await fakeApi(page)
  await page.goto('/memory-map/')
  await expect(page.locator('.row')).toHaveCount(2)
  await page.waitForTimeout(2300)
  await expect(page.getByText('Waking up the demo')).toHaveCount(0)
})

test('an unavailable demo says so', async ({page}) => {
  const state = await fakeApi(page)
  state.fail = {status:503,detail:'x'}
  await page.goto('/memory-map/')
  await expect(page.getByRole('alert')).toHaveText('The demo is not available right now. Try again in a minute.')
})
