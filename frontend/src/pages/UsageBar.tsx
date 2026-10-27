import { useEffect, useState } from 'react'
import { request } from '../api'
import { useAuth } from '../auth'

type Usage = { questions: number; limit: number }

export default function UsageBar({ refreshKey }: { refreshKey: number }) {
  const { user } = useAuth()
  const [usage, setUsage] = useState<Usage | null>(null)
  const admin = user?.role === 'admin'

  useEffect(() => {
    if (!admin) return
    let live = true
    request<Usage>('GET', '/usage')
      .then((u) => { if (live) setUsage(u) })
      .catch(() => undefined)
    return () => { live = false }
  }, [admin, refreshKey])

  if (!admin || !usage) return null
  const warn = usage.questions >= usage.limit * 0.9
  return (
    <p className={`mt-1 text-sm ${warn ? 'font-medium text-amber-700' : 'text-slate-500'}`}>
      Questions this month: {usage.questions} / {usage.limit}
    </p>
  )
}
