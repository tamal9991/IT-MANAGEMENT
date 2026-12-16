import { useCallback, useEffect, useState } from 'react'
import { API_URL, checkAccess, saveAccessCode } from '../api'

const RETRY_MS = 5000

// Deployed site only: waits for the free server to wake up, then asks for the access code if one is set.
export default function AccessGate({ children }) {
  const [state, setState] = useState(API_URL ? 'checking' : 'ok')
  const [code, setCode] = useState('')
  const [wrong, setWrong] = useState(false)
  const check = useCallback(() => checkAccess().then(setState), [])

  useEffect(() => {
    if (state === 'checking') check()
    if (state !== 'offline') return undefined
    const timer = setInterval(check, RETRY_MS)
    return () => clearInterval(timer)
  }, [state, check])

  if (state === 'ok') return children

  const submit = async (e) => {
    e.preventDefault()
    saveAccessCode(code.trim())
    const next = await checkAccess()
    setWrong(next === 'code')
    setState(next)
  }

  return (
    <main className="flex min-h-screen items-center justify-center p-6">
      <div className="w-full max-w-sm">
        <h1 className="text-2xl font-semibold text-slate-900">IT Management</h1>
        {state === 'code' ? (
          <form onSubmit={submit} className="mt-4 space-y-3">
            <label htmlFor="access-code" className="block text-sm text-slate-600">Access code</label>
            <input id="access-code" type="password" autoFocus autoComplete="current-password" required value={code}
              onChange={(e) => setCode(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-transparent px-3 py-2 text-slate-900" />
            {wrong && <p role="alert" className="text-sm text-red-600">That code is not correct. Try again.</p>}
            <button type="submit" className="w-full rounded-lg bg-brick px-3 py-2 font-medium text-on-accent">Open</button>
          </form>
        ) : (
          <p role="status" className="mt-4 text-sm text-slate-600">
            {state === 'offline' ? 'The server is waking up. This can take about a minute.' : 'Connecting…'}
          </p>
        )}
      </div>
    </main>
  )
}
