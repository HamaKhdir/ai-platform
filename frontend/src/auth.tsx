import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { ApiError, request } from './api'

export type User = { id: string; email: string; role: 'admin' | 'member'; is_active: boolean }

type AuthState = {
  user: User | null
  loading: boolean
  login: (slug: string, email: string, password: string) => Promise<void>
  logout: () => Promise<void>
}

const AuthContext = createContext<AuthState | null>(null)

async function fetchMe(): Promise<User | null> {
  try {
    return await request<User>('GET', '/me')
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) return null
    throw e
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)

  const refresh = useCallback(async () => {
    setUser(await fetchMe())
  }, [])

  useEffect(() => {
    let live = true
    fetchMe()
      .catch(() => null)
      .then((u) => {
        if (live) {
          setUser(u)
          setLoading(false)
        }
      })
    return () => {
      live = false
    }
  }, [])

  const login = useCallback(
    async (slug: string, email: string, password: string) => {
      await request('POST', '/auth/login', { slug, email, password })
      await refresh()
    },
    [refresh],
  )

  const logout = useCallback(async () => {
    try {
      await request('POST', '/auth/logout', {})
    } finally {
      setUser(null)
    }
  }, [])

  const value = useMemo(() => ({ user, loading, login, logout }), [user, loading, login, logout])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth(): AuthState {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
