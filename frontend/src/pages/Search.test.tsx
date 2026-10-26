import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import Search from './Search'

const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status }))

function setup(status: number, body: unknown = []) {
  const fetchMock = vi.fn(() => json(body, status))
  vi.stubGlobal('fetch', fetchMock)
  render(<Search />)
  return fetchMock
}

async function ask(text = 'what is x?') {
  const u = userEvent.setup()
  await u.type(screen.getByLabelText('Question'), text)
  await u.click(screen.getByRole('button', { name: 'Search' }))
}

describe('Search', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('renders hits and encodes the query', async () => {
    const f = setup(200, [{ document_id: 'd1', title: 'Doc', position: 2, content: 'hello', score: 0.5 }])
    await ask('a&b c')
    expect(await screen.findByText('hello')).toBeInTheDocument()
    expect(screen.getByText(/Score 0.500/)).toBeInTheDocument()
    expect((f.mock.calls[0] as unknown[])[0]).toBe('/api/search?q=a%26b%20c')
  })

  it('shows HTML in content as plain text, never as elements', async () => {
    setup(200, [{ document_id: 'd1', title: 'Doc', position: 0, content: '<img src=x onerror=alert(1)>', score: 1 }])
    const { container } = { container: document.body }
    await ask()
    expect(await screen.findByText('<img src=x onerror=alert(1)>')).toBeInTheDocument()
    expect(container.querySelector('img')).toBeNull()
  })

  it('disables the button while searching', async () => {
    vi.stubGlobal('fetch', vi.fn(() => new Promise<Response>(() => {})))
    render(<Search />)
    await ask()
    expect(await screen.findByRole('button', { name: 'Searching…' })).toBeDisabled()
  })

  it('shows No results for an empty list', async () => {
    setup(200, [])
    await ask()
    expect(await screen.findByText('No results')).toBeInTheDocument()
  })

  it('maps 429 and 503 to safe messages', async () => {
    setup(429, { detail: 'secret' })
    await ask()
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Too many searches')
    expect(alert).not.toHaveTextContent('secret')
  })

  it('maps 503 to unavailable', async () => {
    setup(503)
    await ask()
    expect(await screen.findByRole('alert')).toHaveTextContent('temporarily unavailable')
  })
})
