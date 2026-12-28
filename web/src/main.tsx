import { useEffect, useRef, useState, type FormEvent } from 'react'
import { createRoot } from 'react-dom/client'
import { Atlas } from './Atlas'
import { api, coordinates, countLabel, displayDate, entryFields, SignInExpired, sorted, type Memory, type Point } from './memories'
import { API, arrive, onRenewed, photoUrl, PROBLEMS, PUBLIC, signOut, token } from './session'
import './style.css'

const problem = arrive()

function Fields({memory,today}: {memory?:Memory; today:string}) {
  return <>
    <label>Title<input name="title" placeholder="A moment to remember" maxLength={120} required pattern=".*\S.*" defaultValue={memory?.title}/></label>
    <label>Date<input type="date" name="date" required defaultValue={memory?.date ?? today}/></label>
    <label>Tags<input name="tags" placeholder="Travel, family, summer" aria-describedby="tag-help" defaultValue={memory?.tags.join(', ')}/></label>
    <small id="tag-help">Separate tags with commas. Up to 32 characters each.</small>
    <label>Notes<textarea name="notes" rows={4} maxLength={4000} placeholder="What happened here?" defaultValue={memory?.notes}/></label>
  </>
}

/** True when a field no longer has the value it was opened with. */
function changed(form: HTMLFormElement | null) {
  return form !== null && [...form.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>('input, textarea')]
    .some(field => field.value !== field.defaultValue)
}

function App() {
  const [items,setItems] = useState<Memory[]>([])
  const [filter,setFilter] = useState('')
  const tags = [...new Set(items.flatMap(item => item.tags))].sort()
  const visible = filter ? items.filter(item => item.tags.includes(filter)) : items
  const [pin,setPin] = useState<Point>()
  const [selected,setSelected] = useState<Memory>()
  const [today,setToday] = useState('')
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState(problem ? PROBLEMS[problem] : '')
  const [canEdit,setCanEdit] = useState(!PUBLIC || token() !== null)
  const [expired,setExpired] = useState(false)
  const [waking,setWaking] = useState(false)
  const [editing,setEditing] = useState(false)
  const form = useRef<HTMLFormElement>(null)

  useEffect(() => {
    const timer = PUBLIC ? setTimeout(() => setWaking(true),2000) : undefined
    Promise.all([api<Memory[]>('memories?limit=500'),api<{date:string}>('today')])
      .then(([list,clock]) => {setItems(list); setToday(clock.date)})
      .catch(() => setError(PUBLIC ? 'The demo is not available right now. Try again in a minute.'
        : 'Cannot reach your journal. Start the API and reload.'))
      .finally(() => {clearTimeout(timer); setWaking(false)})
    return () => clearTimeout(timer)
  }, [])

  useEffect(() => {
    if (expired) return onRenewed(() => {setExpired(false); setError('')})
  }, [expired])

  // Let the browser ask before a reload or closed tab loses unsaved changes.
  useEffect(() => {
    const ask = (event: BeforeUnloadEvent) => { if (changed(form.current)) event.preventDefault() }
    window.addEventListener('beforeunload', ask)
    return () => window.removeEventListener('beforeunload', ask)
  }, [])

  /** Ask before a form with unsaved changes is closed. */
  function mayClose() {
    return !changed(form.current) || window.confirm('Discard your unsaved changes?')
  }

  function leave() {
    if (!mayClose()) return
    signOut()
    setCanEdit(false); setExpired(false); setError(''); setPin(undefined); setEditing(false)
  }

  function show(memory?:Memory) {
    if (busy || !mayClose()) return
    setError(''); setSelected(memory); setPin(undefined); setEditing(false)
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const values = new FormData(event.currentTarget)
    const file = values.get('photo') as File
    if (file && file.size > 8388608) { setError('Choose a photo under 8 MiB.'); return }
    setBusy(true); setError(''); setExpired(false)
    let memory = selected
    try {
      if (pin) {
        memory = await api<Memory>('memories', { method:'POST', headers:{'Content-Type':'application/json'},
          body:JSON.stringify({...pin, ...entryFields(values)}) })
        setFilter('')
      }
      if (memory && file?.size) {
        const upload = new FormData()
        upload.append('file',file)
        memory = await api<Memory>('memories/' + memory.id + '/photo',{method:'POST',body:upload})
      }
    } catch (e) {
      setExpired(e instanceof SignInExpired)
      setError((memory ? 'Photo not saved. ' : '') + (e instanceof Error ? e.message : 'Try again.'))
    } finally {
      if (memory) {
        const result = memory
        setItems(previous => sorted([result,...previous.filter(m => m.id !== result.id)]))
        setSelected(result); setPin(undefined)
      }
      setBusy(false)
    }
  }

  async function saveEdit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || !selected) return
    const values = new FormData(event.currentTarget)
    setBusy(true); setError(''); setExpired(false)
    try {
      const result = await api<Memory>('memories/' + selected.id, {method:'POST',
        headers:{'Content-Type':'application/json'}, body:JSON.stringify(entryFields(values))})
      setItems(previous => sorted(previous.map(m => m.id === result.id ? result : m)))
      if (!result.tags.includes(filter)) setFilter('')
      setSelected(result); setEditing(false)
    } catch (e) {
      setExpired(e instanceof SignInExpired)
      setError(e instanceof Error ? e.message : 'Try again.')
    } finally {
      setBusy(false)
    }
  }

  function toggleEdit(open: boolean) {
    setError(''); setExpired(false); setEditing(open)
  }

  async function remove(memory: Memory) {
    if (busy || !window.confirm(`Delete "${memory.title}"? This also deletes its photo.`)) return
    setBusy(true); setError(''); setExpired(false)
    try {
      await api<void>('memories/' + memory.id, {method:'DELETE'})
      setItems(previous => previous.filter(m => m.id !== memory.id))
      if (!items.some(m => m.id !== memory.id && m.tags.includes(filter))) setFilter('')
      setSelected(undefined); setEditing(false)
    } catch (e) {
      setExpired(e instanceof SignInExpired)
      setError(e instanceof Error ? e.message : 'Try again.')
    } finally {
      setBusy(false)
    }
  }

  return <main>
    <aside>
      <header><svg width="35" height="38" viewBox="0 0 36 40" aria-hidden="true">
        <path fill="#d84e32" fillRule="evenodd" d="M18 39Q2 22 2 16a16 16 0 1 1 32 0q0 7-16 23M18 7l-2.6 6.4L9 16l6.4 2.6L18 25l2.6-6.4L27 16l-6.4-2.6Z"/>
      </svg>Memory Map</header>
      <div className="panel">
        {(selected || pin) && <button className="back" disabled={busy} onClick={() => show()}>← All memories</button>}
        {error && <p role="alert">{error}{expired && <> <a href={API + '/auth/login'} target="_blank" rel="noopener">Sign in again</a>, then save once more here.</>}</p>}
        {waking && <p role="status">Waking up the demo. This can take up to a minute.</p>}
        {!pin && !selected && <>
          <div className="heading"><h1>My memories</h1>{today && <span>{countLabel(visible.length)}</span>}</div>
          <p>{canEdit ? 'Click anywhere on the map to add a memory.' : 'A demo with made-up entries. Choose a pin or an entry to open it.'}</p>
          {tags.length > 0 && <label className="tag-filter">Filter by tag
            <select value={filter} onChange={event => setFilter(event.target.value)}>
              <option value="">All tags</option>
              {tags.map(tag => <option key={tag} value={tag}>{tag}</option>)}
            </select>
          </label>}
          {items.length === 0 && today && <div className="empty">
            <svg width="172" height="115" viewBox="0 0 172 115" aria-hidden="true">
              <g transform="rotate(-8 84 54)"><path fill="white" stroke="#d3c7b2" d="M21 12h126v92H21z"/>
              <path fill="#f3d9b3" d="M28 19h112v67H28z"/><circle cx="105" cy="39" r="13" fill="#dd5838"/>
              <path fill="#84a89a" d="M28 65L64 32l50 54H28z"/><path fill="#285753" d="M28 51l54 23 37-22 21 9v25H28z"/></g>
              <path stroke="#bfa374" strokeWidth="14" opacity=".55" d="M54 15l53-5"/>
            </svg>
            {canEdit ? <><h2>Where will you begin?</h2>
            <p>Your first pin will appear here with its date, notes and photo.</p></>
              : <h2>There are no entries right now.</h2>}
          </div>}
          {visible.map(item => <button key={item.id} className="row" onClick={() => show(item)}>
            {item.has_photo ? <img alt="" src={photoUrl(item.id,320)} loading="lazy"/> : <span className="stamp">✦</span>}
            <span><strong>{item.title}</strong><time>{displayDate(item.date)}</time></span>›
          </button>)}
        </>}
        {selected && !editing && <article>
          <time>{displayDate(selected.date)}</time><h1>{selected.title}</h1>
          <p className="coords">{coordinates(selected)}</p>
          {selected.tags.length > 0 && <ul aria-label="Tags" className="tags">
            {selected.tags.map(tag => <li key={tag}>{tag}</li>)}
          </ul>}
          {selected.has_photo && <img alt={'Photo for '+selected.title} src={photoUrl(selected.id)}/>}
          <p className="notes">{selected.notes}</p>
        </article>}
        {canEdit && selected && editing && <form ref={form} onSubmit={saveEdit} key={'edit-' + selected.id}>
          <h1>Edit memory</h1><p className="coords">{coordinates(selected)}</p>
          <Fields memory={selected} today={today}/>
          <button className="save" disabled={busy}>{busy ? 'Saving…' : 'Save changes'}</button>
          <button type="button" className="cancel" disabled={busy} onClick={() => toggleEdit(false)}>Cancel</button>
        </form>}
        {canEdit && !editing && (pin || (selected && !selected.has_photo)) && <form ref={form} onSubmit={save} key={selected?.id ?? 'new'}>
          {pin && <>
            <h1>New memory</h1><p className="coords">{coordinates(pin)}</p>
            <Fields today={today}/>
          </>}
          <label>Photo<input type="file" name="photo" accept="image/png,image/jpeg" required={!pin}/></label>
          <small>Synthetic JPEG or PNG only · 8 MiB max<br/>{PUBLIC ? 'Hidden photo data is removed.' : 'This lab keeps original photo metadata.'}</small>
          <button className="save" disabled={busy}>{busy ? 'Saving…' : pin ? 'Save memory' : 'Attach photo'}</button>
        </form>}
        {canEdit && selected && !editing && <>
          <button className="edit" disabled={busy} onClick={() => toggleEdit(true)}>Edit</button>
          <button className="delete" disabled={busy} onClick={() => remove(selected)}>Delete</button>
        </>}
        {PUBLIC && <footer>{canEdit ? <button disabled={busy} onClick={leave}>Sign out</button> : <a href={API + '/auth/login'}>Owner sign-in</a>}</footer>}
      </div>
    </aside>
    <Atlas items={visible} selected={selected} pin={pin} canEdit={canEdit} onOpen={show} onPick={point => {
      // Moving the pin of a new memory keeps its form, so there is nothing to ask.
      if (!busy && today && (pin || mayClose())) {setError(''); setSelected(undefined); setPin(point); setEditing(false)}
    }}/>
  </main>
}

createRoot(document.getElementById('root')!).render(<App />)
