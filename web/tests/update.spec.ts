import { expect,test,type Page } from '@playwright/test'

async function add(page:Page, title:string, date:string, photo?:string) {
  await page.getByRole('button',{name:'Pin map centre'}).click()
  await page.getByLabel('Title').fill(title)
  await page.getByLabel('Date').fill(date)
  await page.getByLabel('Tags').fill('river, dusk')
  await page.getByLabel('Notes').fill('Before the edit.')
  if (photo) await page.getByLabel('Photo').setInputFiles(photo)
  await page.getByRole('button',{name:'Save memory'}).click()
  await expect(page.getByRole('heading',{name:title})).toBeVisible()
  await page.getByText('All memories',{exact:false}).click()
}

/** The titles of the two memories of this test, in list order. */
const order = async (page:Page) =>
  (await page.locator('.row strong').allTextContents()).filter(title => title.startsWith('Edit test'))

test('the owner edits a saved memory and keeps its photo', async ({page}) => {
  await page.goto('/')
  await expect(page.locator('.empty, .row').first()).toBeVisible()
  await add(page,'Edit test ferry','2024-03-02','../data/fixtures/london.jpg')
  await add(page,'Edit test tower','2024-03-01')
  expect(await order(page)).toEqual(['Edit test ferry','Edit test tower'])

  const writes: string[] = []
  page.on('request',request => { if (request.method() !== 'GET') writes.push(request.url()) })
  await page.locator('.row',{hasText:'Edit test ferry'}).click()
  const source = await page.locator('article img').getAttribute('src')
  await page.getByRole('button',{name:'Edit',exact:true}).click()
  await expect(page.getByRole('heading',{name:'Edit memory'})).toBeVisible()
  await expect(page.getByLabel('Title')).toHaveValue('Edit test ferry')
  await expect(page.getByLabel('Date')).toHaveValue('2024-03-02')
  await expect(page.getByLabel('Tags')).toHaveValue('river, dusk')
  await expect(page.getByLabel('Notes')).toHaveValue('Before the edit.')
  await expect(page.getByLabel('Photo')).toHaveCount(0)
  await page.getByLabel('Title').fill('Not kept')
  await page.getByRole('button',{name:'Cancel'}).click()
  await expect(page.getByRole('heading',{name:'Edit test ferry'})).toBeVisible()
  await expect(page.locator('form')).toHaveCount(0)
  expect(writes).toEqual([])

  await page.getByRole('button',{name:'Edit',exact:true}).click()
  await page.getByLabel('Title').fill('Edit test boat')
  await page.getByLabel('Date').fill('2024-02-01')
  await page.getByRole('button',{name:'Save changes'}).click()
  await expect(page.getByRole('heading',{name:'Edit test boat'})).toBeVisible()
  await expect(page.getByText('1 February 2024')).toBeVisible()
  const photo = page.locator('article img')
  await expect(photo).toHaveAttribute('src',source!)
  await expect(photo).toHaveJSProperty('naturalWidth',720)
  await page.getByText('All memories',{exact:false}).click()
  expect(await order(page)).toEqual(['Edit test tower','Edit test boat'])

  await page.reload()
  const row = page.locator('.row',{hasText:'Edit test boat'})
  await expect(row).toContainText('1 February 2024')
  await expect(row.locator('img')).toBeVisible()
  expect(await order(page)).toEqual(['Edit test tower','Edit test boat'])
})
