import { expect,test,type Page } from '@playwright/test'
import { API,fakeApi } from './helpers'

const stored = (page:Page) => page.evaluate(() => JSON.stringify(sessionStorage))

async function fill(page:Page) {
  await page.getByRole('button',{name:'Pin map centre'}).click()
  await page.getByLabel('Title').fill('New bridge')
  await page.getByLabel('Date').fill('2025-05-18')
  await page.getByLabel('Tags').fill('city')
  await page.getByLabel('Notes').fill('Windy.')
  await page.getByLabel('Photo').setInputFiles('../data/fixtures/london.jpg')
}

test('the owner can add, attach and delete', async ({page}) => {
  const state = await fakeApi(page)
  await page.goto('/memory-map/#token=abc')
  await expect(page.locator('.row')).toHaveCount(2)
  expect(page.url()).toMatch(/\/memory-map\/$/)
  await expect(page.getByRole('button',{name:'Sign out'})).toBeVisible()
  await expect(page.getByRole('link',{name:'Owner sign-in'})).toHaveCount(0)
  await fill(page)
  await expect(page.getByText('Hidden photo data is removed.')).toBeVisible()
  await page.getByRole('button',{name:'Save memory'}).click()
  await expect(page.getByRole('heading',{name:'New bridge'})).toBeVisible()
  await expect(page.locator('article img')).toBeVisible()
  page.once('dialog',dialog => dialog.accept())
  await page.getByRole('button',{name:'Delete'}).click()
  await expect(page.locator('.row')).toHaveCount(2)
  const seen = state.requests.map(r => [r.method(),r.headers().authorization])
  expect(seen.filter(([method]) => method !== 'GET')).toEqual([['POST','Bearer abc'],['POST','Bearer abc'],['DELETE','Bearer abc']])
  expect(seen.filter(([method,header]) => method === 'GET' && header)).toEqual([])
})

test('the token leaves the address and the history', async ({page}) => {
  await fakeApi(page)
  await page.goto('/memory-map/')
  await page.evaluate(() => { location.hash = 'token=abc'; location.reload() })
  await expect(page.getByRole('button',{name:'Sign out'})).toBeVisible()
  expect(page.url()).not.toContain('token')
  await page.reload()
  await expect(page.getByRole('button',{name:'Sign out'})).toBeVisible()
})

test('sign out returns to the visitor view', async ({page}) => {
  await fakeApi(page)
  await page.goto('/memory-map/#token=abc')
  await page.getByRole('button',{name:'Pin map centre'}).click()
  await page.getByRole('button',{name:'Sign out'}).click()
  await expect(page.locator('form')).toHaveCount(0)
  await expect(page.getByRole('link',{name:'Owner sign-in'})).toBeVisible()
  expect(await stored(page)).toBe('{}')
})

for (const [result,text] of [['denied','Only the owner can sign in.'],['failed','Sign-in did not work. Try again.']]) {
  test('sign-in result ' + result, async ({page}) => {
    await fakeApi(page)
    await page.goto('/memory-map/#signin=' + result)
    await expect(page.getByRole('alert')).toHaveText(text)
    await expect(page.locator('.row')).toHaveCount(2)
    expect(page.url()).not.toContain('signin')
    await expect(page.getByRole('link',{name:'Owner sign-in'})).toBeVisible()
  })
}

test('an expired sign-in keeps the form until a new sign-in in another tab', async ({page,context}) => {
  const state = await fakeApi(page)
  await page.goto('/memory-map/#token=old')
  await expect(page.locator('.row')).toHaveCount(2)
  await fill(page)
  state.fail = {status:401,detail:'Sign in as the owner to change the journal'}
  await page.getByRole('button',{name:'Save memory'}).click()
  await expect(page.getByRole('alert')).toContainText('Your sign-in has expired.')
  const link = page.getByRole('alert').getByRole('link')
  await expect(link).toHaveAttribute('target','_blank')
  await expect(link).toHaveAttribute('href',API+'/auth/login')
  state.fail = undefined
  const other = await context.newPage()
  await fakeApi(other)
  await other.goto('/memory-map/#token=new')
  await expect(page.getByRole('alert')).toHaveCount(0)
  await expect(page.getByLabel('Title')).toHaveValue('New bridge')
  await expect(page.getByLabel('Tags')).toHaveValue('city')
  await expect(page.getByLabel('Notes')).toHaveValue('Windy.')
  await page.getByRole('button',{name:'Save memory'}).click()
  await expect(page.locator('article img')).toBeVisible()
  expect(state.requests.filter(r => r.method() === 'POST').map(r => r.headers().authorization)).toEqual(['Bearer old','Bearer new','Bearer new'])
})

test('a visitor tab does not become an owner tab by itself', async ({page,context}) => {
  await fakeApi(page)
  await page.goto('/memory-map/')
  await expect(page.locator('.row')).toHaveCount(2)
  const other = await context.newPage()
  await fakeApi(other)
  await other.goto('/memory-map/#token=new')
  await expect(other.getByRole('button',{name:'Sign out'})).toBeVisible()
  await expect(page.getByRole('link',{name:'Owner sign-in'})).toBeVisible()
  expect(await stored(page)).toBe('{}')
})

test('a failed save keeps the form and shows the reason', async ({page}) => {
  const state = await fakeApi(page)
  await page.goto('/memory-map/#token=abc')
  await expect(page.locator('.row')).toHaveCount(2)
  await fill(page)
  state.fail = {status:503,detail:'It is not clear if this was saved. Reload before you try again.'}
  await page.getByRole('button',{name:'Save memory'}).click()
  await expect(page.getByRole('alert')).toHaveText('It is not clear if this was saved. Reload before you try again.')
  await expect(page.getByLabel('Title')).toHaveValue('New bridge')
})

async function openEdit(page:Page) {
  await page.locator('.row',{hasText:'Harbour'}).click()
  await page.getByRole('button',{name:'Edit',exact:true}).click()
}

const save = (page:Page) => page.getByRole('button',{name:'Save changes'}).click()

test('an edit sends only the text fields with the token', async ({page}) => {
  const state = await fakeApi(page)
  await page.goto('/memory-map/#token=abc')
  await openEdit(page)
  await page.getByLabel('Title').fill('Old harbour')
  await save(page)
  await expect(page.getByRole('heading',{name:'Old harbour'})).toBeVisible()
  const writes = state.requests.filter(r => r.method() !== 'GET')
  expect(writes.map(r => [r.method(),new URL(r.url()).pathname,r.headers().authorization])).toEqual([['POST','/memories/2','Bearer abc']])
  expect(writes[0].postDataJSON()).toEqual({title:'Old harbour',date:'2025-05-17',notes:'Made up.',tags:['sea']})
})

test('a failed or expired edit keeps the typed values and can be sent again', async ({page,context}) => {
  const state = await fakeApi(page)
  await page.goto('/memory-map/#token=old')
  await openEdit(page)
  await page.getByLabel('Title').fill('Old harbour')
  state.fail = {status:503,detail:'It is not clear if this was saved. Reload before you try again.'}
  await save(page)
  await expect(page.getByRole('alert')).toHaveText('It is not clear if this was saved. Reload before you try again.')
  await expect(page.getByLabel('Title')).toHaveValue('Old harbour')
  state.fail = {status:401,detail:'Sign in as the owner to change the journal'}
  await save(page)
  await expect(page.getByRole('alert')).toContainText('Your sign-in has expired.')
  await expect(page.getByRole('alert')).not.toContainText('Photo not saved')
  await expect(page.getByLabel('Title')).toHaveValue('Old harbour')
  state.fail = undefined
  const other = await context.newPage()
  await fakeApi(other)
  await other.goto('/memory-map/#token=new')
  await expect(page.getByRole('alert')).toHaveCount(0)
  await save(page)
  await expect(page.getByRole('heading',{name:'Old harbour'})).toBeVisible()
  expect(state.requests.filter(r => r.method() === 'POST').map(r => r.headers().authorization)).toEqual(['Bearer old','Bearer old','Bearer new'])
})

test('removing the filtered tag clears the filter', async ({page}) => {
  await fakeApi(page)
  await page.goto('/memory-map/#token=abc')
  await page.getByLabel('Filter by tag').selectOption('sea')
  await openEdit(page)
  await page.getByLabel('Tags').fill('city')
  await save(page)
  await page.getByText('All memories',{exact:false}).click()
  await expect(page.getByLabel('Filter by tag')).toHaveValue('')
  await expect(page.locator('.row',{hasText:'Harbour'})).toBeVisible()
})

test('signing out during an edit closes the form', async ({page}) => {
  await fakeApi(page)
  await page.goto('/memory-map/#token=abc')
  await openEdit(page)
  await page.getByRole('button',{name:'Sign out'}).click()
  await expect(page.locator('form')).toHaveCount(0)
  await expect(page.getByRole('button',{name:'Edit',exact:true})).toHaveCount(0)
  await expect(page.getByRole('heading',{name:'Harbour'})).toBeVisible()
})

const pinCentre = (page:Page) => page.getByRole('button',{name:'Pin map centre'}).click()
const leaving: [string, (page:Page) => Promise<void>, string][] = [
  ['a map click', page => page.locator('.map').click({position:{x:80,y:200}}), 'New memory'],
  ['Pin map centre', pinCentre, 'New memory'],
  ['All memories', page => page.getByRole('button',{name:'All memories'}).click(), 'My memories'],
  ['the pin of the entry', page => page.locator('.pin.active').click(), 'Harbour'],
  ['Sign out', page => page.getByRole('button',{name:'Sign out'}).click(), 'Harbour']
]
for (const [name,leave,heading] of leaving) {
  test('unsaved edits are lost through ' + name + ' only after a question', async ({page}) => {
    await fakeApi(page)
    await page.goto('/memory-map/#token=abc')
    await openEdit(page)
    await page.getByLabel('Notes').fill('Half written')
    const questions: string[] = []
    let accept = false
    page.on('dialog',dialog => {
      questions.push(dialog.message())
      return accept ? dialog.accept() : dialog.dismiss()
    })
    await leave(page)
    await expect(page.getByLabel('Notes')).toHaveValue('Half written')
    expect(questions).toEqual(['Discard your unsaved changes?'])
    accept = true
    await leave(page)
    await expect(page.getByRole('heading',{name:heading,exact:true})).toBeVisible()
    await expect(page.getByRole('heading',{name:'Edit memory'})).toHaveCount(0)
    expect(questions).toHaveLength(2)
  })
}

test('an unchanged edit form closes without a question', async ({page}) => {
  await fakeApi(page)
  await page.goto('/memory-map/#token=abc')
  await openEdit(page)
  let asked = false
  page.on('dialog',dialog => { asked = true; return dialog.dismiss() })
  await pinCentre(page)
  await expect(page.getByRole('heading',{name:'New memory'})).toBeVisible()
  expect(asked).toBe(false)
})

test('a half written new memory is kept until the owner agrees to discard it', async ({page}) => {
  await fakeApi(page)
  await page.goto('/memory-map/#token=abc')
  await pinCentre(page)
  await page.getByLabel('Title').fill('Half written')
  const questions: string[] = []
  page.on('dialog',dialog => { questions.push(dialog.message()); return dialog.dismiss() })
  await page.getByRole('button',{name:'All memories'}).click()
  await expect(page.getByLabel('Title')).toHaveValue('Half written')
  expect(questions).toEqual(['Discard your unsaved changes?'])
})

const unloading: [string, (page:Page) => Promise<void>, string][] = [
  ['an edited memory', openEdit, 'Edit memory'],
  ['a new memory', pinCentre, 'New memory']
]
for (const [name,open,heading] of unloading) {
  test('a reload asks before it loses the text of ' + name, async ({page}) => {
    await fakeApi(page)
    await page.goto('/memory-map/#token=abc')
    await open(page)
    await page.getByLabel('Notes').fill('Half written')
    const dialogs: string[] = []
    page.on('dialog',dialog => { dialogs.push(dialog.type()); return dialog.dismiss() })
    // page.reload() would wait for a navigation that the dismissed dialog cancels.
    await page.evaluate(() => location.reload())
    await expect.poll(() => dialogs).toEqual(['beforeunload'])
    await expect(page.getByRole('heading',{name:heading})).toBeVisible()
    await expect(page.getByLabel('Notes')).toHaveValue('Half written')
  })
}

const editing = (page:Page) => page.getByRole('heading',{name:'Edit memory'})
const settled: [string, (page:Page) => Promise<void>][] = [
  ['nothing was changed', async page => {
    await expect(editing(page)).toBeVisible()
  }],
  ['the change was saved', async page => {
    await page.getByLabel('Title').fill('Old harbour')
    await save(page)
    await expect(page.getByRole('heading',{name:'Old harbour'})).toBeVisible()
  }],
  ['the change was cancelled', async page => {
    await page.getByLabel('Notes').fill('Half written')
    await page.getByRole('button',{name:'Cancel'}).click()
    await expect(editing(page)).toHaveCount(0)
  }]
]
for (const [name,settle] of settled) {
  test('a reload does not ask when ' + name, async ({page}) => {
    await fakeApi(page)
    await page.goto('/memory-map/#token=abc')
    await openEdit(page)
    await settle(page)
    const dialogs: string[] = []
    page.on('dialog',dialog => { dialogs.push(dialog.type()); return dialog.accept() })
    await page.reload()
    await expect(page.getByRole('heading',{name:'My memories'})).toBeVisible()
    expect(dialogs).toEqual([])
  })
}

test('the new sign-in link opens without a question about unsaved text', async ({page,context}) => {
  const state = await fakeApi(page)
  await context.route(API + '/auth/login',route => route.fulfill({contentType:'text/html',body:'<p>Sign-in stand-in</p>'}))
  await page.goto('/memory-map/#token=old')
  await openEdit(page)
  await page.getByLabel('Notes').fill('Half written')
  state.fail = {status:401,detail:'Sign in as the owner to change the journal'}
  await save(page)
  const dialogs: string[] = []
  page.on('dialog',dialog => { dialogs.push(dialog.type()); return dialog.dismiss() })
  const opened = page.waitForEvent('popup')
  await page.getByRole('alert').getByRole('link',{name:'Sign in again'}).click()
  await expect((await opened).getByText('Sign-in stand-in')).toBeVisible()
  expect(dialogs).toEqual([])
  await expect(page.getByLabel('Notes')).toHaveValue('Half written')
})
