import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AuthProvider } from '../auth'
import Login from './Login'

const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status }))

function setup(loginStatus: number, delay = false) {
  const fetchMock = vi.fn((url: string) => {
    if (url === '/api/me') return json({}, 401)
    if (delay) return new Promise<Response>(() => {})
    return json({ detail: 'server secret text' }, loginStatus)
  })
  vi.stubGlobal('fetch', fetchMock)
  render(
    <MemoryRouter initialEntries={['/login']}>
      <AuthProvider>
        <Login />
      </AuthProvider>
    </MemoryRouter>,
  )
  return fetchMock
}

async function submit() {
  const u = userEvent.setup()
  await u.type(await screen.findByLabelText('Organisation'), 'dev')
  await u.type(screen.getByLabelText('Email'), 'a@x.com')
  await u.type(screen.getByLabelText('Password'), 'pw-12345678')
  await u.click(screen.getByRole('button', { name: 'Sign in' }))
}

describe('Login', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('shows one generic message on 401, never server text', async () => {
    setup(401)
    await submit()
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Invalid credentials')
    expect(alert).not.toHaveTextContent('secret')
  })

  it('shows a rate-limit message on 429', async () => {
    setup(429)
    await submit()
    expect(await screen.findByRole('alert')).toHaveTextContent('Too many attempts')
  })

  it('shows an availability message on 503', async () => {
    setup(503)
    await submit()
    expect(await screen.findByRole('alert')).toHaveTextContent('temporarily unavailable')
  })

  it('disables the button while submitting', async () => {
    setup(200, true)
    await submit()
    expect(await screen.findByRole('button', { name: 'Signing in…' })).toBeDisabled()
  })

  it('uses a password field', async () => {
    setup(401)
    expect(await screen.findByLabelText('Password')).toHaveAttribute('type', 'password')
  })
})
