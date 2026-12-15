import { useEffect, useRef, useState } from 'react'
import { AUTO_EXAMPLES, EXAMPLES, SANDBOX_EXAMPLES } from '../examples'
import { Icon } from '../ui'

const EMPTY = { task: '', input: '', expected: '' }
const TOGGLE = 'inline-flex min-h-9 items-center gap-1.5 rounded-full border px-3 text-sm'
const FIELD = 'w-full rounded-xl border border-line bg-soft px-3 py-2.5 font-mono text-sm outline-none focus:border-faint'

// Auto lets the router pick; Tool and Sandbox force a mode.
const MODES = {
  auto: { label: 'Auto', icon: 'spark', examples: AUTO_EXAMPLES,
    placeholder: 'Ask anything or give it a job: it picks chat, a tool or the sandbox',
    title: 'The agent picks: chat, a learned tool, or the Docker sandbox',
    input: 'Input: logs, code or data. Attached input usually means a tool job.',
    expected: 'Expected answer, optional.' },
  tools: { label: 'Tool', icon: 'wrench', examples: EXAMPLES,
    placeholder: 'Describe a task, for example: count failed SSH logins per IP in this auth.log',
    title: 'Always learn or reuse a tested tool',
    input: 'Input: logs, code or JSON. Leave empty to use the task text.',
    expected: 'Expected answer, optional. Leave empty and an LLM judges the result.' },
  sandbox: { label: 'Sandbox', icon: 'terminal', examples: SANDBOX_EXAMPLES,
    placeholder: 'Give it a job in its Linux sandbox: write files, run scripts, run tests, fetch web pages…',
    title: 'Always use the Docker sandbox: shell, files and web downloads',
    input: 'Input: saved as /work/input.txt for the agent to read.',
    expected: 'Expected answer, optional. Leave empty and the answer is not checked.' },
}

const fromExample = (ex) => ({
  form: ex ? { task: ex.task, input: ex.input, expected: ex.expected } : EMPTY,
  open: { input: Boolean(ex?.input), expected: Boolean(ex?.expected) },
})

/** Bottom input box. `initial` is an example picked elsewhere (welcome cards); the parent
    changes this component's key so it starts fresh with that example filled in. */
export default function Composer({ running, onSend, initial }) {
  const [form, setForm] = useState(() => fromExample(initial).form)
  const [open, setOpen] = useState(() => fromExample(initial).open)
  const [mode, setMode] = useState('auto')
  const m = MODES[mode]
  const taskRef = useRef(null)

  function fill(ex) {
    setForm(fromExample(ex).form)
    setOpen(fromExample(ex).open)
    taskRef.current?.focus()
  }

  // an example picked on the welcome screen: focus the box so Enter sends it
  useEffect(() => {
    if (initial) taskRef.current?.focus()
  }, [initial])

  // grow the task box with its text, up to a limit
  useEffect(() => {
    const el = taskRef.current
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 180)}px`
  }, [form.task])

  const canSend = !running && form.task.trim()
  function submit(e) {
    e.preventDefault()
    if (!canSend) return
    onSend({ ...form, mode })
    setForm(EMPTY)
    setOpen({ input: false, expected: false })
  }
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value })

  return (
    <div className="px-4 pb-4 pt-2 sm:px-[3vw]">
      <div className="mx-auto max-w-[780px]">
        <div className="mb-2.5 flex flex-wrap gap-2">
          {m.examples.map((ex) => (
            <button key={ex.label} type="button" disabled={running} onClick={() => fill(ex)}
              className={`min-h-9 rounded-full border px-3.5 text-sm disabled:opacity-50 ${form.task === ex.task ? 'border-ink text-ink' : 'border-line bg-panel text-muted hover:border-faint hover:text-ink'}`}>
              {ex.label}
            </button>
          ))}
        </div>
        <form onSubmit={submit} className="rounded-[20px] border border-line bg-panel pb-2.5 pl-4 pr-3 pt-3 shadow-[0_8px_30px_rgb(20_18_16/0.07)] focus-within:border-faint">
          <label htmlFor="task" className="sr-only">Task</label>
          <textarea id="task" ref={taskRef} rows={1} value={form.task} onChange={set('task')}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) submit(e) }}
            placeholder={m.placeholder}
            className="block w-full resize-none bg-transparent py-0.5 text-base outline-none placeholder:text-faint focus-visible:outline-none" />
          {open.input && (
            <div className="mt-2.5">
              <label htmlFor="input" className="mb-1 block text-[13px] text-muted">{m.input}</label>
              <textarea id="input" value={form.input} onChange={set('input')} placeholder="Paste auth.log, df -h output or source code" className={`${FIELD} min-h-24 resize-y`} />
            </div>
          )}
          {open.expected && (
            <div className="mt-2.5">
              <label htmlFor="expected" className="mb-1 block text-[13px] text-muted">{m.expected}</label>
              <input id="expected" value={form.expected} onChange={set('expected')} placeholder='{"203.0.113.7": 3}' className={FIELD} />
            </div>
          )}
          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            {[['input', 'clip', 'Input'], ['expected', 'check', 'Expected']].map(([key, icon, label]) => (
              <button key={key} type="button" aria-pressed={open[key]} onClick={() => setOpen({ ...open, [key]: !open[key] })}
                className={`${TOGGLE} ${open[key] ? 'border-ink bg-ink text-paper' : 'border-line text-muted hover:text-ink'}`}>
                <Icon name={icon} className="h-3.5 w-3.5" />{label}
              </button>
            ))}
            <div role="radiogroup" aria-label="Mode" className="inline-flex rounded-full border border-line p-0.5">
              {Object.entries(MODES).map(([key, opt]) => (
                <button key={key} type="button" role="radio" aria-checked={mode === key} title={opt.title} onClick={() => setMode(key)}
                  className={`inline-flex min-h-8 items-center gap-1.5 rounded-full px-3 text-sm ${mode === key ? 'bg-brick text-paper' : 'text-muted hover:text-ink'}`}>
                  <Icon name={opt.icon} className="h-3.5 w-3.5" />{opt.label}
                </button>
              ))}
            </div>
            <span className="ml-1 hidden text-[13px] text-faint sm:inline">Enter to send, Shift + Enter for a new line</span>
            <button type="submit" disabled={!canSend} aria-label="Send"
              className="ml-auto grid h-11 w-11 place-items-center rounded-full bg-ink text-paper disabled:cursor-not-allowed disabled:opacity-25">
              {running ? <span className="h-4 w-4 animate-spin rounded-full border-2 border-current border-r-transparent" /> : <Icon name="send" className="h-[18px] w-[18px]" />}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
