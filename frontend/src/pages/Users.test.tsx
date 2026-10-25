import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthProvider } from '../auth'
import Users from './Users'

const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status }))

const me = { id: 'u1', email: 'me@x.com', role: 'admin', is_active: true }
const other = { id: 'u2', email: 'other@x.com', role: 'member', is_active: true }

type Handler = (url: string, init?: RequestInit) => Promise<Response>

function setup(handler: Handler) {
  const fetchMock = vi.fn((url: string, init?: RequestInit) => {
    if (url === '/api/me') return json(me)
    return handler(url, init)
  })
  vi.stubGlobal('fetch', fetchMock)
  render(
    <MemoryRouter>
      <AuthProvider>
        <Users />
      </AuthProvider>
    </MemoryRouter>,
  )
  return fetchMock
}

describe('Users', () => {
  beforeEach(() => {
    document.cookie = 'csrf_token=tok; path=/'
  })
  afterEach(() => {
    vi.unstubAllGlobals()
    document.cookie = 'csrf_token=; path=/; max-age=0'
  })

  it('lists users and disables actions on your own row', async () => {
    setup(() => json([me, other]))
    await screen.findByText('other@x.com')
    expect(screen.getAllByRole('row')).toHaveLength(3)
    const own = (await screen.findByText('me@x.com')).closest('tr')!
    expect(own.querySelectorAll('button:disabled')).toHaveLength(2)
    const them = screen.getByText('other@x.com').closest('tr')!
    expect(them.querySelectorAll('button:disabled')).toHaveLength(0)
  })

  it('sends only the changed field on PATCH', async () => {
    const f = setup((_, init) => json(init?.method === 'PATCH' ? { ...other, is_active: false } : [me, other]))
    await userEvent.setup().click(
      within((await screen.findByText('other@x.com')).closest('tr')!).getByRole('button', { name: 'Deactivate' }),
    )
    const call = f.mock.calls.find((c) => (c[1] as RequestInit | undefined)?.method === 'PATCH')!
    expect(call[0]).toBe('/api/admin/users/u2')
    expect(JSON.parse((call[1] as RequestInit).body as string)).toEqual({ is_active: false })
  })

  it.each([
    ['last_admin', 'Cannot remove the last admin'],
    ['exists', 'User already exists'],
  ])('maps %s to a safe message', async (code, text) => {
    setup((_, init) => (init?.method === 'PATCH' ? json({ detail: code }, 409) : json([me, other])))
    await userEvent.setup().click(
      within((await screen.findByText('other@x.com')).closest('tr')!).getByRole('button', { name: 'Deactivate' }),
    )
    expect(await screen.findByRole('alert')).toHaveTextContent(text)
  })

  it('adds a user with a password field and clears the form', async () => {
    const f = setup((_, init) => (init?.method === 'POST' ? json({ ...other }, 201) : json([me, other])))
    const u = userEvent.setup()
    await u.type(await screen.findByLabelText('Email'), 'new@x.com')
    const pw = screen.getByLabelText('Password')
    expect(pw).toHaveAttribute('type', 'password')
    await u.type(pw, 'long-enough-pw-1')
    await u.click(screen.getByRole('button', { name: 'Add user' }))
    await vi.waitFor(() => expect(screen.getByLabelText('Email')).toHaveValue(''))
    const post = f.mock.calls.find((c) => (c[1] as RequestInit | undefined)?.method === 'POST')!
    expect(JSON.parse((post[1] as RequestInit).body as string)).toEqual({
      email: 'new@x.com', password: 'long-enough-pw-1', role: 'member',
    })
  })
})
