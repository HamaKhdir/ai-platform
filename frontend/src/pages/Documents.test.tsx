import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import Documents from './Documents'

const DOCS = [
  { id: 'd1', title: 'Policy', source_type: 'docx', char_count: 120, created_at: '2026-02-01T10:00:00Z' },
  { id: 'd2', title: 'Notes', source_type: null, char_count: null, created_at: '2026-01-01T10:00:00Z' },
]

function setup(del = 204, list: unknown = DOCS) {
  const f = vi.fn((_url: string, init?: RequestInit) =>
    init?.method === 'DELETE'
      ? Promise.resolve(new Response(null, { status: del }))
      : Promise.resolve(new Response(JSON.stringify(list), { status: 200 })))
  vi.stubGlobal('fetch', f)
  render(<Documents />)
  return f
}

describe('Documents', () => {
  beforeEach(() => { document.cookie = 'csrf_token=tok; path=/' })
  afterEach(() => {
    vi.unstubAllGlobals()
    document.cookie = 'csrf_token=; path=/; max-age=0'
  })

  it('lists documents with type and size', async () => {
    setup()
    expect(await screen.findByText('Policy')).toBeInTheDocument()
    expect(screen.getByText('120 characters')).toBeInTheDocument()
    expect(screen.getByText('Notes')).toBeInTheDocument()
  })

  it('shows an empty message', async () => {
    setup(204, [])
    expect(await screen.findByText('No documents yet.')).toBeInTheDocument()
  })

  it('needs a second click to delete, then removes the row with csrf', async () => {
    const f = setup()
    const u = userEvent.setup()
    await u.click((await screen.findAllByRole('button', { name: 'Delete' }))[0])
    expect(f.mock.calls.filter(([, i]) => i?.method === 'DELETE')).toHaveLength(0)
    await u.click(screen.getByRole('button', { name: 'Confirm delete' }))
    await vi.waitFor(() => expect(screen.queryByText('Policy')).toBeNull())
    const call = f.mock.calls.find(([, i]) => i?.method === 'DELETE')!
    expect(call[0]).toBe('/api/documents/d1')
    expect((call[1] as { headers: Record<string, string> }).headers['X-CSRF-Token']).toBe('tok')
    expect(screen.getByText('Notes')).toBeInTheDocument()
  })

  it('cancel keeps the document and sends nothing', async () => {
    const f = setup()
    const u = userEvent.setup()
    await u.click((await screen.findAllByRole('button', { name: 'Delete' }))[0])
    await u.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(screen.getByText('Policy')).toBeInTheDocument()
    expect(f.mock.calls.filter(([, i]) => i?.method === 'DELETE')).toHaveLength(0)
  })

  it('shows a safe message on 404', async () => {
    setup(404)
    const u = userEvent.setup()
    await u.click((await screen.findAllByRole('button', { name: 'Delete' }))[0])
    await u.click(screen.getByRole('button', { name: 'Confirm delete' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Document not found')
  })
})
