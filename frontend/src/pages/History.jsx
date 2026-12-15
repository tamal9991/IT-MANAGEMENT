import { useState } from 'react'
import { useFetch } from '../api'
import { ButtonLink, Empty, ErrorBox, Icon, Loading, OutcomeChip, PageHeader, fmtSeconds, outcome, timeAgo } from '../ui'

const FILTERS = [
  ['all', 'All'],
  ['learned', 'Learned'],
  ['reused', 'Reused'],
  ['sandbox', 'Sandbox'],
  ['failed', 'Not solved'],
]

// the Sandbox tab shows every sandbox run, failed ones too
const matches = (t, key) => (key === 'sandbox' ? t.mode === 'workspace' : outcome(t).key === key)

function dayLabel(epochSeconds) {
  const d = new Date(epochSeconds * 1000)
  const today = new Date()
  const yesterday = new Date(today)
  yesterday.setDate(today.getDate() - 1)
  if (d.toDateString() === today.toDateString()) return 'Today'
  if (d.toDateString() === yesterday.toDateString()) return 'Yesterday'
  return d.toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' })
}

function groupByDay(tasks) {
  const groups = []
  for (const t of tasks) {
    const label = dayLabel(t.created_at)
    const last = groups.at(-1)
    if (last?.label === label) last.tasks.push(t)
    else groups.push({ label, tasks: [t] })
  }
  return groups
}

function Summary({ tasks }) {
  const solved = tasks.filter((t) => t.status === 'solved')
  const learned = tasks.filter((t) => outcome(t).key === 'learned').length
  const reused = tasks.filter((t) => outcome(t).key === 'reused')
  const avg = (list) => (list.length ? list.reduce((s, t) => s + t.duration_ms, 0) / list.length : 0)
  const items = [
    ['Tasks run', tasks.length, `${solved.length} solved`],
    ['Success rate', `${Math.round((solved.length / tasks.length) * 100)}%`, `${tasks.length - solved.length} not solved`],
    ['Tools learned', learned, 'new tools written and saved'],
    ['Reuse speed', fmtSeconds(avg(reused)), `average over ${reused.length} reuses`],
  ]
  return (
    <div className="mb-6 grid grid-cols-2 overflow-hidden rounded-2xl border border-line bg-panel lg:grid-cols-4">
      {items.map(([label, value, hint], i) => (
        <div key={label} className={`p-4 ${i % 2 ? 'border-l border-line' : ''} ${i > 1 ? 'border-t border-line lg:border-t-0' : ''} ${i === 2 ? 'lg:border-l' : ''}`}>
          <div className="text-sm text-muted">{label}</div>
          <div className="mt-1 text-2xl font-bold tabular-nums text-ink">{value}</div>
          <div className="mt-0.5 text-xs text-faint">{hint}</div>
        </div>
      ))}
    </div>
  )
}

function TaskRow({ t }) {
  const failed = t.status !== 'solved'
  return (
    <a href={`#/tasks/${t.id}`} className="group flex items-start gap-4 px-4 py-3.5 hover:bg-soft sm:px-5">
      <div className="min-w-0 flex-1">
        <p className="line-clamp-2 text-[15px] leading-snug text-ink">{t.task}</p>
        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs text-muted">
          <OutcomeChip task={t} />
          <span className="tabular-nums">{fmtSeconds(t.duration_ms)}</span>
          <span className="tabular-nums">{t.llm_calls} LLM call{t.llm_calls === 1 ? '' : 's'}</span>
          {t.mode === 'workspace'
            ? <span className="tabular-nums">{t.attempts} step{t.attempts === 1 ? '' : 's'}</span>
            : t.attempts > 1 && <span className={`tabular-nums ${failed ? '' : 'text-warn'}`}>{t.attempts} attempts</span>}
        </div>
      </div>
      <div className="flex shrink-0 items-center gap-2 pt-0.5 text-xs text-faint">
        <span className="hidden sm:inline">#{t.id} · {timeAgo(t.created_at)}</span>
        <Icon name="chevron" className="h-4 w-4 transition group-hover:translate-x-0.5 group-hover:text-ink" />
      </div>
    </a>
  )
}

export default function History({ refresh }) {
  const { data, error } = useFetch('/api/tasks?limit=1000', refresh)
  const [filter, setFilter] = useState('all')
  const [query, setQuery] = useState('')
  if (error) return <ErrorBox message={`Could not load tasks: ${error}`} />
  if (!data) return <Loading />

  const header = <PageHeader title="Tasks" subtitle="Everything the agent has run. Open one to see each step it took." />
  if (data.length === 0) {
    return <>{header}<Empty icon="history" title="No tasks yet" action={<ButtonLink href="#/chat">Start a chat</ButtonLink>} /></>
  }

  const count = (f) => (f === 'all' ? data.length : data.filter((t) => matches(t, f)).length)
  const q = query.trim().toLowerCase()
  const shown = data
    .filter((t) => filter === 'all' || matches(t, filter))
    .filter((t) => !q || t.task.toLowerCase().includes(q) || (outcome(t).tool ?? '').includes(q))

  return (
    <>
      {header}
      <Summary tasks={data} />

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <div className="flex rounded-xl bg-soft p-1" role="tablist">
          {FILTERS.map(([key, label]) => (
            <button key={key} role="tab" aria-selected={filter === key} onClick={() => setFilter(key)}
              className={`rounded-lg px-3 py-1.5 text-sm ${filter === key ? 'bg-panel font-semibold text-ink shadow-sm' : 'text-muted hover:text-ink'}`}>
              {label} <span className="ml-0.5 text-xs tabular-nums text-faint">{count(key)}</span>
            </button>
          ))}
        </div>
        <label className="relative ml-auto w-full sm:w-72">
          <Icon name="search" className="absolute left-3 top-2.5 h-4 w-4 text-faint" />
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search tasks or tools…"
            className="w-full rounded-xl border border-line bg-panel py-2 pl-9 pr-3 text-sm" />
        </label>
      </div>

      {shown.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-line p-10 text-center text-sm text-muted">No tasks match.</p>
      ) : (
        <div className="space-y-6">
          {groupByDay(shown).map((g) => (
            <section key={g.label}>
              <h2 className="mb-2 px-1 text-xs font-semibold uppercase tracking-wider text-faint">
                {g.label} <span className="font-normal">· {g.tasks.length}</span>
              </h2>
              <div className="divide-y divide-line overflow-hidden rounded-2xl border border-line bg-panel">
                {g.tasks.map((t) => <TaskRow key={t.id} t={t} />)}
              </div>
            </section>
          ))}
        </div>
      )}
    </>
  )
}
