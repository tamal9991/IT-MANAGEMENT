import { useState } from 'react'
import { postJson, useFetch } from '../api'
import { Card, Icon, PageHeader } from '../ui'

function Row({ label, children }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 py-3 last:border-0">
      <dt className="text-sm text-slate-500">{label}</dt>
      <dd className="font-mono text-sm text-slate-800">{children}</dd>
    </div>
  )
}

function ResetLibrary({ running, onReset }) {
  const [step, setStep] = useState('idle') // idle -> confirm -> done (no browser confirm() popups)
  const [error, setError] = useState(null)
  async function click() {
    if (step !== 'confirm') return setStep('confirm')
    try {
      await postJson('/api/reset')
      setStep('done')
      onReset()
    } catch (err) {
      setError(err.message)
      setStep('idle')
    }
  }
  return (
    <Card title="Danger zone" className="border-red-200">
      <p className="text-sm text-slate-600">
        Delete every skill in the live library. Task history stays. Use this before a demo to show the agent learning from scratch.
      </p>
      <div className="mt-4 flex items-center gap-3">
        <button onClick={click} disabled={running}
          className={`rounded-lg px-4 py-2 text-sm font-medium disabled:opacity-50 ${step === 'confirm' ? 'bg-red-600 text-white hover:bg-red-700' : 'border border-red-300 text-red-700 hover:bg-red-50'}`}>
          {step === 'confirm' ? 'Click again to delete all skills' : 'Reset skill library'}
        </button>
        {step === 'confirm' && <button onClick={() => setStep('idle')} className="text-sm text-slate-500 hover:underline">Cancel</button>}
        {step === 'done' && <span className="flex items-center gap-1 text-sm text-green-700"><Icon name="check" className="h-4 w-4" />Library cleared</span>}
        {running && <span className="text-xs text-slate-500">Wait for the running task to finish.</span>}
      </div>
      {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
    </Card>
  )
}

const ABILITIES = [
  ['write_file', 'Write files'], ['read_file', 'Read files'], ['run_shell', 'Run shell commands'], ['list_dir', 'List folders'],
  ['fetch_url', 'Download web pages (fetch_url)'], ['no_network', 'Code inside has no internet'],
  ['no_system_write', 'Writing outside /work blocked'],
]

// Runs each sandbox tool for real (POST /api/sandbox/check) and shows pass/fail per ability.
function AbilityCheck() {
  const [state, setState] = useState({ phase: 'idle', checks: null, error: null })
  async function run() {
    setState({ phase: 'running', checks: null, error: null })
    try {
      const { checks } = await postJson('/api/sandbox/check')
      setState({ phase: 'done', checks: Object.fromEntries(checks.map((c) => [c.key, c])), error: null })
    } catch (err) {
      setState({ phase: 'idle', checks: null, error: err.message })
    }
  }
  const { phase, checks, error } = state
  return (
    <div className="mt-4 rounded-xl border border-line p-4">
      <div className="mb-3 flex items-center justify-between gap-3">
        <h3 className="text-sm font-semibold text-slate-800">What the agent can do in the sandbox</h3>
        <button type="button" onClick={run} disabled={phase === 'running'}
          className="rounded-lg border border-line px-3 py-1.5 text-sm text-ink hover:bg-soft disabled:opacity-50">
          {phase === 'running' ? 'Checking…' : phase === 'done' ? 'Check again' : 'Run check'}
        </button>
      </div>
      <ul className="grid gap-2 sm:grid-cols-2">
        {ABILITIES.map(([key, label]) => {
          const c = checks?.[key]
          const mark = !c ? 'text-faint' : c.ok ? 'text-ok' : 'text-red-600'
          return (
            <li key={key} className="flex items-center gap-2 text-sm" title={c?.detail || undefined}>
              <Icon name={!c ? 'spark' : c.ok ? 'check' : 'x'} className={`h-4 w-4 shrink-0 ${mark}`} />
              <span className="text-ink">{label}</span>
              <span className={`ml-auto text-xs font-medium ${mark}`}>{!c ? (phase === 'running' ? '…' : 'not checked') : c.ok ? 'pass' : 'fail'}</span>
            </li>
          )
        })}
      </ul>
      {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
      <p className="mt-3 text-xs text-slate-500">The check runs each tool once in a real container, about 5 seconds.</p>
    </div>
  )
}

function SandboxCard() {
  const { data, error } = useFetch('/api/sandbox', 0)
  const on = data?.on
  return (
    <Card title="Sandbox" className="xl:col-span-2"
      action={data && (
        <span className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-sm font-semibold ${on ? 'bg-ok-soft text-ok' : 'bg-red-50 text-red-700'}`}>
          <span className="h-2 w-2 rounded-full bg-current" />{on ? 'On' : 'Off'}
        </span>
      )}>
      {error && <p className="text-sm text-red-600">Could not check the sandbox: {error}</p>}
      {!data && !error && <p className="text-sm text-slate-400">Checking…</p>}
      {data && (
        <>
          <p className="mb-3 text-sm text-slate-600">
            {on
              ? 'All code runs inside Docker: generated tools, their tests, saved skills and every Sandbox-mode command. Each run is a fresh container.'
              : `${data.error}. No code can run until Docker is started (the agent fails closed, it never runs code on your machine).`}
          </p>
          <dl className="grid gap-x-8 sm:grid-cols-2">
            <div>
              <Row label="Engine">{data.engine ?? 'not available'}</Row>
              <Row label="Image">{data.image} {on && (data.image_ready ? '· ready' : '· builds on first use')}</Row>
              <Row label="Network (code)">{data.network === 'none' ? 'blocked' : data.network}</Row>
              <Row label="Internet">{data.internet}</Row>
              <Row label="Allowed sites">{data.fetch_domains}</Row>
              <Row label="Installed packages">{data.packages?.length ? data.packages.join(', ') : 'none yet (installed on demand)'}</Row>
              <Row label="Filesystem">{data.filesystem}</Row>
              <Row label="User">{data.user}, no API keys</Row>
            </div>
            <div>
              <Row label="Memory / CPU">{data.memory} · {data.cpus} CPU</Row>
              <Row label="Max processes">{data.max_processes}</Row>
              <Row label="Tool test limit">{data.timeout_s} s per run</Row>
              <Row label="Shell command limit">{data.shell_timeout_s} s per command</Row>
              <Row label="Sandbox-mode steps">up to {data.max_steps}</Row>
            </div>
          </dl>
          {on && <AbilityCheck />}
          {data.allowed_packages && (
            <p className="mt-3 text-xs text-slate-500">
              <b>Allowed packages</b> (installed only when a tool or the agent needs one): {data.allowed_packages.join(', ')}.
            </p>
          )}
          <p className="mt-3 text-xs text-slate-500">
            Turn on <b>Sandbox</b> in the chat to let the agent use run_shell, read_file, write_file and list_dir in its own /work folder.
          </p>
        </>
      )}
    </Card>
  )
}

export default function Settings({ running, onReset }) {
  const health = useFetch('/api/health', 0)
  const quota = useFetch('/api/quota', 0)
  const q = quota.data?.free_model_daily_requests
  return (
    <>
      <PageHeader title="Settings" subtitle="Backend, model, sandbox and library maintenance." />
      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="LLM provider">
          {health.error ? <p className="text-sm text-red-600">Backend offline: {health.error}</p> : (
            <dl>
              <Row label="Status">{health.data ? <span className="text-green-700">● online</span> : '…'}</Row>
              <Row label="Model">{health.data?.model ?? '…'}</Row>
              <Row label="Base URL">{health.data?.base_url ?? '…'}</Row>
              <Row label="Reply cache">{health.data ? (health.data.cache ? 'on' : 'off') : '…'}</Row>
            </dl>
          )}
          <p className="mt-3 text-xs text-slate-500">Change these in <code>backend/.env</code> and restart the backend. The API key is never shown.</p>
        </Card>
        <Card title="Free quota today">
          {quota.error && <p className="text-sm text-red-600">{quota.error}</p>}
          {!quota.data && !quota.error && <p className="text-sm text-slate-400">Checking…</p>}
          {quota.data && !q && <p className="text-sm text-slate-500">Not available for this provider.</p>}
          {q && (
            <>
              <div className="text-3xl font-bold tabular-nums">{q.remaining} <span className="text-base font-normal text-slate-500">/ {q.limit} left</span></div>
              <div className="mt-3 h-2 overflow-hidden rounded-full bg-slate-100">
                <div className="h-full rounded-full bg-blue-600" style={{ width: `${(q.used / q.limit) * 100}%` }} />
              </div>
              <p className="mt-2 text-xs text-slate-500">{q.used} requests used today. Cached replies cost nothing.</p>
            </>
          )}
        </Card>
        <SandboxCard />
        <div className="xl:col-span-2"><ResetLibrary running={running} onReset={onReset} /></div>
        <Card title="About" className="xl:col-span-2">
          <p className="text-sm text-slate-600">
            <b>IT Management</b> is an AI agent that learns from its failures: when no skill fits a task it writes a
            Python tool with pytest tests, runs them in a Docker sandbox, and saves passing tools for reuse. In
            Sandbox mode it can also write files, read files and run shell commands in its own isolated folder.
            Built with FastAPI, LangGraph, SQLite, ChromaDB, Docker, React, Tailwind and Recharts.
          </p>
        </Card>
      </div>
    </>
  )
}
