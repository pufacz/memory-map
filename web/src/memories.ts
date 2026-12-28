import { API, token } from './session'

export type Point = { latitude: number; longitude: number }
export type Memory = Point & { id: number; title: string; date: string; notes: string; has_photo: boolean; tags: string[] }

export function parseTags(text: string) {
  const tags = text.split(',').map(tag => tag.trim().toLowerCase()).filter(Boolean)
  return [...new Set(tags)]
}

/** The text fields of the new and edit forms, ready to send. */
export function entryFields(form: FormData) {
  const tags = parseTags(String(form.get('tags') ?? ''))
  if (tags.some(tag => [...tag].length > 32)) throw new Error('Use at most 32 characters per tag.')
  return {title:form.get('title'), date:form.get('date'), notes:form.get('notes'), tags}
}

export function coordinates(point: Point) {
  const {latitude: lat, longitude: lng} = point
  return Math.abs(lat).toFixed(4) + '° ' + (lat < 0 ? 'S' : 'N') + '   ' +
         Math.abs(lng).toFixed(4) + '° ' + (lng < 0 ? 'W' : 'E')
}

export function displayDate(value: string) {
  return new Intl.DateTimeFormat('en-GB', {dateStyle:'long', timeZone:'UTC'}).format(new Date(value))
}

export function countLabel(count: number) {
  return count + (count === 1 ? ' memory' : ' memories')
}

export function sorted(items: Memory[]) {
  return [...items].sort((a,b) => b.date.localeCompare(a.date) || b.id - a.id)
}

export class SignInExpired extends Error {}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const owner = token()
  if (init && owner) init = {...init, headers:{...init.headers, Authorization:'Bearer ' + owner}}
  const response = await fetch(API + '/' + path, init)
  if (response.status === 401) throw new SignInExpired('Your sign-in has expired.')
  if (!response.ok) {
    const {detail} = await response.json().catch(() => ({}))
    throw new Error(typeof detail === 'string' ? detail : 'Could not complete the request. Check the API and your entry.')
  }
  return response.status === 204 ? undefined as T : response.json()
}
