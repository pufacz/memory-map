import { expect, test } from 'vitest'
import { coordinates, displayDate, sorted } from './memories'

test('retains the calendar day', () => expect(displayDate('2025-05-17')).toBe('17 May 2025'))
test('uses hemispheres for negative values', () =>
  expect(coordinates({latitude:-32, longitude:-20})).toBe('32.0000° S   20.0000° W'))
test('newest first with stable tie break', () => {
  const memory = {title:'Day', date:'2020-03-01', latitude:0, longitude:0, notes:'', has_photo:false}
  const items = [1,2].map(id => ({...memory,id}))
  expect(sorted(items).map(m => m.id)).toEqual([2,1])
  expect(items[0].id).toBe(1)
})
