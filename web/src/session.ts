const address: string = import.meta.env.VITE_API_URL || ''
/** The public site has its own API address. The local app uses the development proxy. */
export const PUBLIC = address !== ''
export const API = PUBLIC ? address.replace(/\/$/,'') : '/api'

export type Problem = 'denied' | 'failed'
export const PROBLEMS: Record<Problem,string> = {
  denied: 'Only the owner can sign in.',
  failed: 'Sign-in did not work. Try again.'
}
const KEY = 'memory-map-owner'

export function readReturn(hash: string): {token?: string; problem?: Problem} {
  const token = /^#token=([\w.-]+)$/.exec(hash)
  if (token) return {token:token[1]}
  const problem = /^#signin=(denied|failed)$/.exec(hash)
  return problem ? {problem:problem[1] as Problem} : {}
}

export const token = () => PUBLIC ? sessionStorage.getItem(KEY) : null
export const signOut = () => sessionStorage.removeItem(KEY)

/** Take the sign-in result out of the address before anything else happens. */
export function arrive(): Problem | undefined {
  if (!PUBLIC) return
  const result = readReturn(location.hash)
  if (result.token || result.problem) history.replaceState(null,'',location.pathname + location.search)
  if (result.token) {
    sessionStorage.setItem(KEY,result.token)
    const channel = new BroadcastChannel(KEY)
    channel.postMessage(result.token)
    channel.close()
  }
  return result.problem
}

/** Wait for a new sign-in in another tab. Returns a function that stops waiting. */
export function onRenewed(done: () => void) {
  const channel = new BroadcastChannel(KEY)
  channel.onmessage = event => {
    sessionStorage.setItem(KEY,String(event.data))
    done()
  }
  return () => channel.close()
}

export function photoUrl(id: number, size?: 320) {
  return API + '/memories/' + id + '/photo' + (PUBLIC && size ? '/thumbnail/' + size : '')
}
