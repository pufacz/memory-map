import { expect, test } from 'vitest'
import { coordinates, displayDate, sorted, parseTags, countLabel, entryFields } from './memories'

test('labels the number of memories', () =>
  expect([0,1,2,12].map(countLabel)).toEqual(['0 memories', '1 memory', '2 memories', '12 memories']))

test('trims and deduplicates comma-separated tags', () => {
  expect(parseTags('  Sea , ,SEA, Rock ')).toEqual(['sea', 'rock'])
})

function filled(tags: string) {
  const form = new FormData()
  for (const [name,value] of Object.entries({title:'Day', date:'2020-03-01', notes:'Rain.', tags}))
    form.append(name,value)
  return form
}

test('reads the text fields with cleaned tags', () =>
  expect(entryFields(filled(' Sea,sea, Sky '))).toEqual({title:'Day', date:'2020-03-01', notes:'Rain.', tags:['sea','sky']}))

test('accepts a tag of 32 characters and no more', () => {
  expect(entryFields(filled('x'.repeat(32))).tags).toEqual(['x'.repeat(32)])
  expect(() => entryFields(filled('x'.repeat(33)))).toThrow('Use at most 32 characters per tag.')
})

test('retains the calendar day', () => expect(displayDate('2025-05-17')).toBe('17 May 2025'))
test('uses hemispheres for negative values', () =>
  expect(coordinates({latitude:-32, longitude:-20})).toBe('32.0000° S   20.0000° W'))
test('newest first with stable tie break', () => {
  const memory = {title:'Day', date:'2020-03-01', latitude:0, longitude:0, notes:'', has_photo:false, tags:[]}
  const items = [1,2].map(id => ({...memory,id}))
  expect(sorted(items).map(m => m.id)).toEqual([2,1])
  expect(items[0].id).toBe(1)
})
