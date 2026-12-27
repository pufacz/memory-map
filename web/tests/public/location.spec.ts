import { expect,test,type Page } from '@playwright/test'
import { fakeApi } from './helpers'

// A made-up test position.
const here = {latitude:48.8584, longitude:2.2945}
const coords = /48\.8584° N[\s\S]*2\.2945° E/
const blocked = 'Location access is blocked. Allow it for this site in your browser, or pick a point on the map.'
const notFound = 'Could not find your location. Try again, or pick a point on the map.'

type Answer = (code?:number) => void
type Stubbed = Window & {asked:number; answer:Answer}

/** Replaces the browser's location. The test decides when and how each request is answered. */
async function stubLocation(page:Page) {
  await page.addInitScript(position => {
    const stubbed = window as unknown as Stubbed
    stubbed.asked = 0
    navigator.geolocation.getCurrentPosition = (success,failure) => {
      stubbed.asked++
      stubbed.answer = code => {
        if (code) failure!({code} as GeolocationPositionError)
        else success({coords:position} as GeolocationPosition)
      }
    }
  },here)
}

const answer = (page:Page,code?:number) => page.evaluate(c => (window as unknown as Stubbed).answer(c),code)

async function open(page:Page) {
  const state = await fakeApi(page)
  await page.goto('/memory-map/#token=abc')
  // A pin is ignored until the journal has loaded.
  await expect(page.locator('.row')).toHaveCount(2)
  return state
}

async function allow(page:Page) {
  await page.context().grantPermissions(['geolocation'])
  await page.context().setGeolocation(here)
}

const button = (page:Page) => page.getByRole('button',{name:'My location'})

/** How far the tip of the new pin is from the middle of the map, in pixels. */
async function offCentre(page:Page) {
  const map = (await page.locator('.map').boundingBox())!
  const pin = (await page.locator('.pin.active').boundingBox())!
  return {
    x:Math.abs(pin.x + pin.width / 2 - (map.x + map.width / 2)),
    y:Math.abs(pin.y + pin.height - (map.y + map.height / 2))
  }
}

test('a click centres the map on the current position and pins it', async ({page}) => {
  await allow(page)
  await open(page)
  await button(page).click()
  await expect(page.getByRole('heading',{name:'New memory'})).toBeVisible()
  await expect(page.locator('.coords')).toHaveText(coords)
  const off = await offCentre(page)
  expect(off.x).toBeLessThanOrEqual(2)
  expect(off.y).toBeLessThanOrEqual(2)
  // The zoom shows in how much longitude 100 pixels cover: 0.0021° at zoom 16, 0.0043° at zoom 15.
  const map = (await page.locator('.map').boundingBox())!
  await page.locator('.map').click({position:{x:map.width / 2 + 100, y:map.height / 2}})
  await expect(page.locator('.coords')).not.toHaveText(coords)
  const east = Number((await page.locator('.coords').textContent())!.match(/([\d.]+)° E/)![1]) - here.longitude
  expect(east).toBeGreaterThan(0)
  expect(east).toBeLessThan(0.0025)
})

test('a memory saved at the current position sends it, then the photo', async ({page}) => {
  await allow(page)
  const state = await open(page)
  await button(page).click()
  await page.getByLabel('Title').fill('Here now')
  await page.getByLabel('Photo').setInputFiles('../data/fixtures/london.jpg')
  await page.getByRole('button',{name:'Save memory'}).click()
  await expect(page.locator('article img')).toBeVisible()
  const posts = state.requests.filter(r => r.method() === 'POST')
  expect(posts.map(r => new URL(r.url()).pathname)).toEqual(['/memories','/memories/3/photo'])
  expect(posts[0].postDataJSON()).toMatchObject(here)
})

test('the button works with the keyboard', async ({page}) => {
  await allow(page)
  await open(page)
  await button(page).focus()
  await page.keyboard.press('Enter')
  await expect(page.locator('.coords')).toHaveText(coords)
  const off = await offCentre(page)
  expect(off.x).toBeLessThanOrEqual(2)
  expect(off.y).toBeLessThanOrEqual(2)
})

test('blocked access is explained and can be tried again', async ({page}) => {
  await stubLocation(page)
  await open(page)
  await button(page).click()
  await answer(page,1)
  await expect(page.getByRole('alert')).toHaveText(blocked)
  await expect(page.locator('.pin.active')).toHaveCount(0)
  await expect(page.locator('form')).toHaveCount(0)
  await expect(button(page)).toBeEnabled()
})

for (const [name,code] of [['an unavailable position',2],['a timeout',3]] as const) {
  test(name + ' is explained, and a later try works', async ({page}) => {
    await stubLocation(page)
    await open(page)
    await button(page).click()
    await answer(page,code)
    await expect(page.getByRole('alert')).toHaveText(notFound)
    await expect(page.locator('.pin.active')).toHaveCount(0)
    await button(page).click()
    await answer(page)
    await expect(page.getByRole('alert')).toHaveCount(0)
    await expect(page.locator('.coords')).toHaveText(coords)
  })
}

test('a late position does not replace a point picked in the meantime', async ({page}) => {
  await stubLocation(page)
  await open(page)
  await button(page).click()
  await expect(page.getByRole('button',{name:'Finding your location…'})).toBeDisabled()
  await page.locator('.map').click({position:{x:80,y:200}})
  await expect(button(page)).toBeEnabled()
  const picked = await page.locator('.coords').textContent()
  const before = await page.locator('.pin.active').boundingBox()
  await answer(page)
  await expect(page.locator('.coords')).toHaveText(picked!)
  expect(await page.locator('.pin.active').boundingBox()).toEqual(before)
})

test('a late position does not close an entry opened in the meantime', async ({page}) => {
  await stubLocation(page)
  await open(page)
  await button(page).click()
  await page.locator('.row',{hasText:'Harbour'}).click()
  await expect(button(page)).toBeEnabled()
  const before = await page.locator('.pin.active').boundingBox()
  await answer(page)
  await expect(page.getByRole('heading',{name:'Harbour'})).toBeVisible()
  await expect(page.locator('form')).toHaveCount(0)
  expect(await page.locator('.pin.active').boundingBox()).toEqual(before)
})

test('typed text stays when the pin moves to the current position', async ({page}) => {
  await allow(page)
  await open(page)
  await page.getByRole('button',{name:'Pin map centre'}).click()
  await page.getByLabel('Title').fill('Half written')
  await button(page).click()
  await expect(page.locator('.coords')).toHaveText(coords)
  await expect(page.getByLabel('Title')).toHaveValue('Half written')
})

test('the location is not asked for before a click', async ({page}) => {
  await stubLocation(page)
  await open(page)
  const asked = () => page.evaluate(() => (window as unknown as Stubbed).asked)
  expect(await asked()).toBe(0)
  await button(page).click()
  expect(await asked()).toBe(1)
})

for (const size of [{width:1280,height:720},{width:390,height:844}]) {
  test(`both map buttons fit at ${size.width}x${size.height}`, async ({page}) => {
    await page.setViewportSize(size)
    await open(page)
    const box = async (selector:string) => (await page.locator(selector).boundingBox())!
    const map = await box('.map')
    const mine = await box('.locate >> nth=1')
    const centre = await box('.locate >> nth=0')
    const credit = await box('.leaflet-control-attribution')
    type Box = typeof map
    const apart = (a:Box,b:Box) => a.x + a.width <= b.x || b.x + b.width <= a.x || a.y + a.height <= b.y || b.y + b.height <= a.y
    for (const b of [mine,centre]) {
      expect(b.x).toBeGreaterThanOrEqual(map.x)
      expect(b.y).toBeGreaterThanOrEqual(map.y)
      expect(b.x + b.width).toBeLessThanOrEqual(map.x + map.width)
      expect(b.y + b.height).toBeLessThanOrEqual(map.y + map.height)
      expect(apart(b,credit)).toBe(true)
    }
    expect(apart(mine,centre)).toBe(true)
  })
}
