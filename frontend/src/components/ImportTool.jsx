import { useState } from 'react'
import { postJson } from '../api'
import { Icon } from '../ui'

const FIELD = 'w-full rounded-xl border border-line bg-soft px-3 py-2.5 text-base outline-none focus:border-faint'
const SAMPLE = `def slugify(title: str) -> str:
    """Turn a blog title into a URL slug."""
    words = "".join(c if c.isalnum() else " " for c in title.lower()).split()
    return "-".join(words)
`

/** Paste your own function; the backend checks it, writes tests, runs them and saves it. */
export default function ImportTool({ onImported }) {
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState({ code: '', name: '', description: '' })
  const [state, setState] = useState({ status: 'idle' }) // idle | working | done | failed
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value })

  async function submit(e) {
    e.preventDefault()
    if (!form.code.trim() || state.status === 'working') return
    setState({ status: 'working' })
    try {
      const res = await postJson('/api/tools/import', { code: form.code, name: form.name.trim() || null, description: form.description })
      if (res.ok) {
        setState({ status: 'done', tool: res.tool, output: res.output })
        setForm({ code: '', name: '', description: '' })
        onImported(res.tool)
      } else {
        setState({ status: 'failed', error: res.error, output: res.output })
      }
    } catch (err) {
      setState({ status: 'failed', error: err.message })
    }
  }

  if (!open) {
    return (
      <button type="button" onClick={() => setOpen(true)}
        className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-ink px-4 text-[15px] font-semibold text-paper hover:opacity-90">
        <Icon name="plus" className="h-4 w-4" />Import your own tool
      </button>
    )
  }

  const working = state.status === 'working'
  return (
    <form onSubmit={submit} className="mt-6 flex flex-col gap-3 rounded-2xl border border-line bg-panel p-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="m-0 text-lg font-semibold">Import your own tool</h2>
          <p className="m-0 mt-1 text-sm text-muted">
            Paste one Python function (standard library, or an allowed package such as pyyaml or pandas). The agent checks it for safety, writes tests for it, runs them in the sandbox, and saves it if they pass.
          </p>
        </div>
        <button type="button" onClick={() => setOpen(false)} aria-label="Close" className="grid h-9 w-9 shrink-0 place-items-center rounded-lg text-faint hover:bg-soft">
          <Icon name="x" className="h-4 w-4" />
        </button>
      </div>
      <label htmlFor="imp-code" className="text-[13px] text-muted">
        Function code <button type="button" className="ml-2 text-brick hover:underline" onClick={() => setForm({ ...form, code: SAMPLE })}>use a sample</button>
      </label>
      <textarea id="imp-code" value={form.code} onChange={set('code')} rows={10} required spellCheck={false}
        placeholder={'def my_tool(text: str) -> dict:\n    """What it does."""\n    ...'} className={`${FIELD} resize-y font-mono text-sm`} />
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="text-[13px] text-muted">Function name, if the code has several
          <input value={form.name} onChange={set('name')} placeholder="slugify" className={`${FIELD} mt-1 font-mono`} />
        </label>
        <label className="text-[13px] text-muted">Description, optional
          <input value={form.description} onChange={set('description')} placeholder="The agent writes one if empty" className={`${FIELD} mt-1`} />
        </label>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" disabled={working || !form.code.trim()}
          className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-ink px-4 font-semibold text-paper disabled:opacity-40">
          {working ? <span className="h-4 w-4 animate-spin rounded-full border-2 border-current border-r-transparent" /> : <Icon name="flask" className="h-4 w-4" />}
          {working ? 'Checking, writing tests, running them…' : 'Test and import'}
        </button>
        {working && <span className="text-sm text-faint">Usually under a minute.</span>}
      </div>
      {state.status === 'done' && (
        <div className="rounded-xl bg-ok-soft px-3 py-2.5 text-sm">
          <b>{state.tool.name}</b> passed its tests and is now in the live library. The agent will reuse it on matching tasks.
        </div>
      )}
      {state.status === 'failed' && (
        <div className="flex flex-col gap-2 rounded-xl bg-brick-soft px-3 py-2.5 text-sm">
          <span>Not imported: {state.error}</span>
          {state.output && <pre className="m-0 max-h-60 overflow-auto whitespace-pre-wrap font-mono text-[13px]">{state.output}</pre>}
        </div>
      )}
    </form>
  )
}
