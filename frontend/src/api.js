import { useEffect, useState } from 'react'


// Talks to the FastAPI backend through the Vite proxy (/api and /ws).

export async function getJson(path) {
  const res = await fetch(path)
  if (!res.ok) throw new Error(`${path} failed: ${res.status}`)
  return res.json()
}

export async function postJson(path, body) {
  const init = body === undefined ? { method: 'POST' }
    : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
  const res = await fetch(path, init)
  if (!res.ok) throw new Error(`${path} failed: ${res.status}`)
  return res.json()
}

// Opens a WebSocket, sends the task, calls onEvent for every streamed step.
// Resolves with the final {type: "done", ...} message.
export function runTask(payload, onEvent) {
  return new Promise((resolve, reject) => {
    const proto = location.protocol === 'https:' ? 'wss' : 'ws'
    const ws = new WebSocket(`${proto}://${location.host}/ws/run`)
    let finished = false
    ws.onopen = () => ws.send(JSON.stringify(payload))
    ws.onmessage = (e) => {
      const msg = JSON.parse(e.data)
      onEvent(msg)
      if (msg.type === 'done') {
        finished = true
        resolve(msg)
      }
    }
    ws.onerror = () => reject(new Error('Connection to the backend failed. Is uvicorn running?'))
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
