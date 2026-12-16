import { useEffect, useState } from 'react'


// Talks to the FastAPI backend: through the Vite proxy on this computer, or at VITE_API_URL when deployed.
export const API_URL = (import.meta.env.VITE_API_URL ?? '').replace(/\/+$/, '')
const CODE_KEY = 'itm-access-code'

export const saveAccessCode = (code) => sessionStorage.setItem(CODE_KEY, code)
const accessCode = () => sessionStorage.getItem(CODE_KEY) ?? ''
const authHeaders = () => (accessCode() ? { 'X-Access-Code': accessCode() } : {})

// 'ok', 'code' (access code needed) or 'offline' (e.g. a free server still waking up)
export async function checkAccess() {
  try {
    const res = await fetch(`${API_URL}/api/graph`, { headers: authHeaders() })
    if (res.status === 401) return 'code'
    return res.ok ? 'ok' : 'offline'
  } catch {
    return 'offline'
  }
}

export async function getJson(path) {
  const res = await fetch(API_URL + path, { headers: authHeaders() })
  if (!res.ok) throw new Error(`${path} failed: ${res.status}`)
  return res.json()
}

export async function postJson(path, body) {
  const init = body === undefined ? { method: 'POST', headers: authHeaders() }
    : { method: 'POST', headers: { 'Content-Type': 'application/json', ...authHeaders() }, body: JSON.stringify(body) }
  const res = await fetch(API_URL + path, init)
  if (!res.ok) throw new Error(`${path} failed: ${res.status}`)
  return res.json()
}

// Opens a WebSocket, sends the task, calls onEvent for every streamed step.
// Resolves with the final {type: "done", ...} message.
export function runTask(payload, onEvent) {
  return new Promise((resolve, reject) => {
    const base = (API_URL || location.origin).replace(/^http/, 'ws') // https -> wss
    const ws = new WebSocket(`${base}/ws/run`)
    let finished = false
    ws.onopen = () => ws.send(JSON.stringify({ ...payload, access_code: accessCode() }))
    ws.onmessage = (e) => {
      const msg = JSON.parse(e.data)
      onEvent(msg)
      if (msg.type === 'done') {
        finished = true
        resolve(msg)
      }
    }
    ws.onerror = () => reject(new Error('Connection to the backend failed. Is the server running?'))
    ws.onclose = () => {
      if (!finished) reject(new Error('Connection closed before the task finished'))
    }
  })
}

// Text box value -> JSON value. Valid JSON is parsed, anything else stays a string, empty is null.
export function parseField(text) {
  if (!text.trim()) return null
  try {
    return JSON.parse(text)
  } catch {
    return text
  }
}

// Loads `path` whenever `refresh` changes. Returns {data, error}.
export function useFetch(path, refresh) {
  const [state, setState] = useState({ data: null, error: null })
  useEffect(() => {
    let alive = true // ignore replies that arrive after the component moved on
    getJson(path)
      .then((data) => alive && setState({ data, error: null }))
      .catch((err) => alive && setState({ data: null, error: err.message }))
    return () => {
      alive = false
    }
  }, [path, refresh])
  return state
}
