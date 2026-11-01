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

  async function openFileTab() {
    const u = userEvent.setup()
    await u.click(screen.getByRole('tab', { name: 'File' }))
    return u
  }

  it('uploads a chosen file as multipart form data with csrf', async () => {
    const f = setup(201, { id: 'x' })
    const u = await openFileTab()
    await u.upload(screen.getByLabelText('File'), new File(['hello'], 'Policy.txt', { type: 'text/plain' }))
    await u.type(screen.getByLabelText('File title (optional)'), '  Handbook  ')
    await u.click(screen.getByRole('button', { name: 'Upload file' }))
    expect(await screen.findByRole('status')).toHaveTextContent('Document uploaded')
    const [url, init] = f.mock.calls[0] as unknown as [string, RequestInit & { headers: Record<string, string> }]
    expect(url).toBe('/api/documents/file')
    expect(init.body).toBeInstanceOf(FormData)
    const form = init.body as FormData
    expect((form.get('file') as File).name).toBe('Policy.txt')
    expect(form.get('title')).toBe('Handbook')
    expect(init.headers['Content-Type']).toBeUndefined()
    expect(init.headers['X-CSRF-Token']).toBe('tok123')
  })

  it('keeps the file button disabled until a file is chosen', async () => {
    setup(201, {})
    await openFileTab()
    expect(screen.getByRole('button', { name: 'Upload file' })).toBeDisabled()
  })

  it('shows only the matching form for the active tab', async () => {
    setup(201, {})
    expect(screen.getByLabelText('Text')).toBeInTheDocument()
    expect(screen.queryByLabelText('File title (optional)')).toBeNull()
    await openFileTab()
    expect(screen.getByLabelText('File title (optional)')).toBeInTheDocument()
    expect(screen.queryByLabelText('Text')).toBeNull()
  })

  it.each([
    [413, 'too large'],
    [415, 'Only .txt, .md, .docx and .pdf'],
    [422, 'could not be read as text'],
  ])('maps file error %i to a safe message', async (status, text) => {
    setup(status, { detail: 'internal secret' })
    const u = await openFileTab()
    await u.upload(screen.getByLabelText('File'), new File(['x'], 'a.txt', { type: 'text/plain' }))
    await u.click(screen.getByRole('button', { name: 'Upload file' }))
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(text)
    expect(alert).not.toHaveTextContent('secret')
  })

  it('says a PDF is being processed, but a text file is simply uploaded', async () => {
    setup(202, { id: 'x' })
    const u = await openFileTab()
    await u.upload(screen.getByLabelText('File'), new File(['%PDF'], 'a.pdf', { type: 'application/pdf' }))
    await u.click(screen.getByRole('button', { name: 'Upload file' }))
    expect(await screen.findByRole('status')).toHaveTextContent('being processed')
  })

  it('does not say processing for a text file', async () => {
    setup(201, { id: 'x' })
    const u = await openFileTab()
    await u.upload(screen.getByLabelText('File'), new File(['hi'], 'a.txt', { type: 'text/plain' }))
    await u.click(screen.getByRole('button', { name: 'Upload file' }))
    const status = await screen.findByRole('status')
    expect(status).toHaveTextContent('Document uploaded')
    expect(status).not.toHaveTextContent('processed')
  })

  it('shows a hint until a file is chosen and resets the input after upload', async () => {
    setup(201, { id: 'x' })
    const u = await openFileTab()
    expect(screen.getByText('Choose a file first.')).toBeInTheDocument()
    const input = screen.getByLabelText('File') as HTMLInputElement
    await u.upload(input, new File(['hi'], 'a.txt', { type: 'text/plain' }))
    expect(screen.queryByText('Choose a file first.')).toBeNull()
    await u.click(screen.getByRole('button', { name: 'Upload file' }))
    expect(await screen.findByRole('status')).toBeInTheDocument()
    expect((screen.getByLabelText('File') as HTMLInputElement).files).toHaveLength(0)
    expect(screen.getByText('Choose a file first.')).toBeInTheDocument()
  })

  it('only offers the supported file types in the file chooser', async () => {
    setup(201, {})
    await openFileTab()
    expect(screen.getByLabelText('File')).toHaveAttribute('accept', '.txt,.md,.docx,.pdf')
    expect(screen.getByText('Supported: TXT, MD, DOCX (up to 2 MB), PDF (up to 25 MB)')).toBeInTheDocument()
  })
})
