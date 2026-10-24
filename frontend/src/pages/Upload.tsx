import { useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, request } from '../api'

function messageFor(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.status === 403) return 'Admin access required'
    if (e.status === 422) return 'Document has no text'
    if (e.status === 429) return 'Too many uploads, try again later'
    if (e.status === 502 || e.status === 503) return 'Upload is temporarily unavailable'
  }
  return 'Something went wrong'
}

export default function Upload() {
  const [title, setTitle] = useState('')
  const [text, setText] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState(false)
  const [busy, setBusy] = useState(false)

  async function onSubmit(ev: FormEvent) {
    ev.preventDefault()
    setBusy(true)
    setError(null)
    setDone(false)
    try {
      await request('POST', '/documents', { title: title.trim(), text })
      setDone(true)
      setTitle('')
      setText('')
    } catch (e) {
      setError(messageFor(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section>
      <h1>Upload</h1>
      <form onSubmit={onSubmit}>
        <label>
          Title
          <input value={title} maxLength={500} onChange={(e) => setTitle(e.target.value)} required />
        </label>
        <label>
          Text
          <textarea value={text} maxLength={200000} onChange={(e) => setText(e.target.value)} required />
        </label>
        <button type="submit" disabled={busy}>{busy ? 'Uploading…' : 'Upload'}</button>
      </form>
      {error && <p role="alert">{error}</p>}
      {done && <p role="status">Document uploaded</p>}
    </section>
  )
}
