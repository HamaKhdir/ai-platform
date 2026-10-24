import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import Upload from './Upload'

const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status }))

function setup(status: number, body: unknown = {}) {
  const fetchMock = vi.fn(() => json(body, status))
  vi.stubGlobal('fetch', fetchMock)
  render(<Upload />)
  return fetchMock
}

async function fillAndSubmit() {
  const u = userEvent.setup()
  await u.type(screen.getByLabelText('Title'), '  Policy  ')
  await u.type(screen.getByLabelText('Text'), 'hello world')
  await u.click(screen.getByRole('button', { name: 'Upload' }))
}

describe('Upload', () => {
  beforeEach(() => {
    document.cookie = 'csrf_token=tok123; path=/'
  })
  afterEach(() => {
    vi.unstubAllGlobals()
    document.cookie = 'csrf_token=; path=/; max-age=0'
  })

  it('posts title and text with the csrf header, then clears the form', async () => {
    const f = setup(201, { id: 'secret-doc-id' })
    await fillAndSubmit()
    expect(await screen.findByRole('status')).toHaveTextContent('Document uploaded')
    const [url, init] = f.mock.calls[0] as unknown as [string, RequestInit & { headers: Record<string, string> }]
    expect(url).toBe('/api/documents')
    expect(JSON.parse(init.body as string)).toEqual({ title: 'Policy', text: 'hello world' })
    expect(init.headers['X-CSRF-Token']).toBe('tok123')
    expect(screen.getByLabelText('Title')).toHaveValue('')
    expect(document.body.textContent).not.toContain('secret-doc-id')
  })

  it('maps 403 to an admin message without server text', async () => {
    setup(403, { detail: 'internal secret' })
    await fillAndSubmit()
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Admin access required')
    expect(alert).not.toHaveTextContent('secret')
  })

  it.each([
    [422, 'no text'],
    [429, 'Too many'],
    [503, 'temporarily unavailable'],
  ])('maps %i to a safe message', async (status, text) => {
    setup(status, { detail: 'internal secret' })
    await fillAndSubmit()
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(text)
    expect(alert).not.toHaveTextContent('secret')
  })

  it('disables the button while uploading', async () => {
    vi.stubGlobal('fetch', vi.fn(() => new Promise<Response>(() => {})))
    render(<Upload />)
    await fillAndSubmit()
    expect(await screen.findByRole('button', { name: 'Uploading…' })).toBeDisabled()
  })
})
