import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import Ask from './Ask'

const auth = vi.hoisted(() => ({ role: 'member' as 'admin' | 'member' }))
vi.mock('../auth', () => ({ useAuth: () => ({ user: { role: auth.role } }) }))

const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status }))

function setup(status: number, body: unknown = {}) {
  const fetchMock = vi.fn(() => json(body, status))
  vi.stubGlobal('fetch', fetchMock)
  render(<Ask />)
  return fetchMock
}

async function ask(text = '  when is the festival?  ') {
  const u = userEvent.setup()
  await u.type(screen.getByLabelText('Question'), text)
  await u.click(screen.getByRole('button', { name: 'Ask' }))
}

describe('Ask', () => {
  beforeEach(() => {
    document.cookie = 'csrf_token=tok; path=/'
  })
  afterEach(() => {
    vi.unstubAllGlobals()
    document.cookie = 'csrf_token=; path=/; max-age=0'
  })

  it('posts the question with csrf and shows the answer with sources', async () => {
    const f = setup(200, {
      answer: 'It is held annually [1].',
      sources: [{ document_id: 'doc-1', title: 'Bawze', position: 0, score: 0.547 }],
    })
    await ask()
    expect(await screen.findByText('It is held annually [1].')).toBeInTheDocument()
    expect(screen.getByText(/Bawze · chunk 0 · Score 0.547/)).toBeInTheDocument()
    const [url, init] = f.mock.calls[0] as unknown as [string, RequestInit & { headers: Record<string, string> }]
    expect(url).toBe('/api/ask')
    expect(JSON.parse(init.body as string)).toEqual({ q: 'when is the festival?' })
    expect(init.headers['X-CSRF-Token']).toBe('tok')
  })

  it('shows answer text as plain text, never as html', async () => {
    setup(200, { answer: '<img src=x onerror=alert(1)>', sources: [] })
    await ask()
    expect(await screen.findByText('<img src=x onerror=alert(1)>')).toBeInTheDocument()
    expect(document.body.querySelector('img')).toBeNull()
  })

  it('hides the sources section when there are none', async () => {
    setup(200, { answer: "Sorry, I couldn't find this information.", sources: [] })
    await ask()
    expect(await screen.findByText("Sorry, I couldn't find this information.")).toBeInTheDocument()
    expect(screen.queryByText('Sources')).toBeNull()
  })

  it.each([
    [429, 'Too many questions'],
    [502, 'temporarily unavailable'],
    [503, 'temporarily unavailable'],
  ])('maps %i to a safe message', async (status, text) => {
    setup(status, { detail: 'internal secret' })
    await ask()
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(text)
    expect(alert).not.toHaveTextContent('secret')
  })

  it('disables the button while thinking', async () => {
    vi.stubGlobal('fetch', vi.fn(() => new Promise<Response>(() => {})))
    render(<Ask />)
    await ask()
    expect(await screen.findByRole('button', { name: 'Thinking…' })).toBeDisabled()
  })

  it('explains that the monthly limit is reached', async () => {
    setup(429, { detail: 'budget_exceeded' })
    await ask()
    expect(await screen.findByRole('alert')).toHaveTextContent('Monthly question limit reached')
  })

  it('keeps the generic message for a plain 429', async () => {
    setup(429, { detail: 'too many questions' })
    await ask()
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Too many questions')
    expect(alert).not.toHaveTextContent('Monthly')
  })
})
