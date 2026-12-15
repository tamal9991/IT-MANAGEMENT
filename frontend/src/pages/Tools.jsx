import { useState } from 'react'
import { useFetch } from '../api'
import ImportTool from '../components/ImportTool'
import { go } from '../router'
import { CodeBlock, Empty, ErrorBox, Icon, Loading } from '../ui'

const LIBS = [['all', 'All'], ['live', 'Live'], ['bench_train', 'Benchmark']]
const base = (name) => name.replace(/_v\d+$/, '')
const version = (name) => Number(name.match(/_v(\d+)$/)?.[1] ?? 1)
const rate = (t) => (t.times_used ? Math.round((100 * t.times_succeeded) / t.times_used) : null)
const lineCount = (code) => code.split('\n').length
const keyOf = (t) => `${t.library}/${t.name}`

function Figures({ tools }) {
  const used = tools.reduce((n, t) => n + t.times_used, 0)
  const ok = tools.reduce((n, t) => n + t.times_succeeded, 0)
  const figs = [
    [tools.length, 'tools in the library'],
    [used, 'times used'],
    [used ? `${Math.round((100 * ok) / used)}%` : '–', 'of uses succeeded'],
    [tools.reduce((n, t) => n + lineCount(t.code), 0).toLocaleString(), 'lines of code'],
  ]
  return (
    <div className="my-6 flex flex-wrap gap-x-9 gap-y-3">
      {figs.map(([v, label]) => (
        <div key={label} className="flex flex-col">
          <b className="text-[30px] font-bold leading-tight tabular-nums">{v}</b>
          <span className="text-sm text-muted">{label}</span>
        </div>
      ))}
    </div>
  )
}

function Detail({ tool, all }) {
  const r = rate(tool)
  const family = all.filter((o) => o.library === tool.library && base(o.name) === base(tool.name)).sort((a, b) => version(a.name) - version(b.name))
  const newer = family.some((o) => version(o.name) > version(tool.name))
  const wrong = tool.times_used - tool.times_succeeded
  const when = new Date(tool.created_at * 1000).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
  return (
    <article className="flex flex-col gap-4 rounded-2xl border border-line bg-panel p-5 lg:sticky lg:top-4 sm:p-6">
      <h2 className="m-0 break-words font-mono text-[22px] font-bold leading-tight">{tool.name}</h2>
      <p className="m-0 text-muted">{tool.description}</p>
      <div className="break-words rounded-xl bg-soft px-3 py-2.5 font-mono text-[13px]">{tool.signature}</div>
      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
        {[[tool.times_used, 'Times used'], [tool.times_succeeded, 'Succeeded'], [r === null ? '–' : `${r}%`, 'Success rate', `Reliability score ${Math.round(tool.reliability * 100)}% (used to rank tools)`], [lineCount(tool.code), 'Lines of code']].map(([v, label, hint]) => (
          <div key={label} title={hint} className="rounded-xl bg-soft px-3 py-2.5">
            <b className="block text-[22px] font-bold tabular-nums">{v}</b>
            <span className="text-[13px] text-muted">{label}</span>
          </div>
        ))}
      </div>
      {tool.retired && (
        <div className="rounded-xl bg-brick-soft px-3 py-2.5 text-sm">
          Retired: it was wrong in {wrong} of {tool.times_used} uses, so the agent no longer offers it for new tasks.
        </div>
      )}
      {newer && (
        <div className="rounded-xl bg-brick-soft px-3 py-2.5 text-sm">
          A newer version of this tool exists.{' '}
          {wrong > 0
            ? `This one gave a wrong answer in ${wrong} of ${tool.times_used} uses, so the agent wrote a better one.`
            : 'The agent wrote it when a task needed behaviour this version did not have.'}
        </div>
      )}
      {family.length > 1 && (
        <div className="flex flex-wrap items-center gap-1.5 text-sm text-muted">
          Versions
          {family.map((o) => (
            <a key={o.name} href={`#/tools/${keyOf(o)}`} aria-current={o === tool}
              className={`inline-flex min-h-8 items-center rounded-full border px-3 font-mono text-[13px] ${o === tool ? 'border-ink bg-ink text-paper' : 'border-line text-ink'}`}>
              v{version(o.name)}
            </a>
          ))}
        </div>
      )}
      <p className="m-0 text-[13px] text-faint">
        {tool.source_task_id ? 'Written by the agent' : 'Imported by you'} {when}
        {tool.source_task_id && <> for <a className="text-brick hover:underline" href={`#/tasks/${tool.source_task_id}`}>task #{tool.source_task_id}</a></>}
        {' '}· {tool.library === 'live' ? 'live library' : 'benchmark library'}
      </p>
      <h3 className="-mb-2 mt-0 text-[15px] font-semibold">Code</h3>
      <CodeBlock code={tool.code} name="tool.py" />
      <h3 className="-mb-2 mt-0 text-[15px] font-semibold">Tests it wrote for itself</h3>
      <CodeBlock code={tool.tests || '# no tests stored'} name="test_tool.py" />
    </article>
  )
}

export default function Tools({ refresh, selected }) {
  const [imported, setImported] = useState(0)
  const { data, error } = useFetch('/api/tools', refresh + imported)
  const [lib, setLib] = useState('all')
  const [query, setQuery] = useState('')
  if (error) return <ErrorBox message={`Could not load tools: ${error}`} />
  if (!data) return <Loading />

  const shown = data.filter((t) => (lib === 'all' || t.library === lib) && `${t.name} ${t.description}`.toLowerCase().includes(query.toLowerCase()))
  const active = data.find((t) => keyOf(t) === selected) ?? shown[0]

  return (
    <>
      <h1 className="m-0 mb-2.5 text-[clamp(32px,4vw,44px)] font-bold leading-[1.05] tracking-tight">Tools</h1>
      <p className="m-0 mb-5 max-w-[40em] text-[17px] text-muted">
        Every tool in the agent's library. Each one is a Python function that passed its own tests in the sandbox before it was saved.
      </p>
      <ImportTool onImported={(tool) => { setImported((n) => n + 1); go(`/tools/live/${tool.name}`) }} />
      {data.length === 0 ? (
        <div className="mt-8"><Empty icon="wrench" title="No tools yet" action={<a className="text-brick" href="#/chat">Ask the agent something</a>}>When no saved tool fits a task, the agent writes one. It shows up here.</Empty></div>
      ) : (
        <>
          <Figures tools={data} />
          <div className="mb-4 flex flex-wrap items-center gap-2.5">
            <div className="inline-flex rounded-xl bg-soft p-[3px]" role="group" aria-label="Library">
              {LIBS.map(([key, label]) => (
                <button key={key} type="button" aria-pressed={lib === key} onClick={() => setLib(key)}
                  className={`min-h-[38px] rounded-[9px] px-3.5 text-sm ${lib === key ? 'bg-panel font-semibold text-ink shadow-sm' : 'text-muted'}`}>
                  {label}<small className="ml-1 text-faint">{key === 'all' ? data.length : data.filter((t) => t.library === key).length}</small>
                </button>
              ))}
            </div>
            <label className="relative w-full sm:ml-auto sm:w-80">
              <Icon name="search" className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-faint" />
              <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search tools" aria-label="Search tools"
                className="min-h-11 w-full rounded-xl border border-line bg-panel pl-9 pr-3 text-base outline-none focus:border-faint" />
            </label>
          </div>
          <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.35fr)]">
            <div className="flex flex-col overflow-hidden rounded-2xl border border-line bg-panel">
              {shown.length === 0 && <p className="m-0 p-4 text-muted">No tool matches.</p>}
              {shown.map((t) => {
                const r = rate(t)
                const replaced = data.some((o) => o.library === t.library && base(o.name) === base(t.name) && version(o.name) > version(t.name))
                return (
                  <button key={keyOf(t)} type="button" onClick={() => go(`/tools/${keyOf(t)}`)} aria-current={t === active}
                    className={`grid grid-cols-[minmax(0,1fr)_auto] gap-x-3.5 gap-y-0.5 border-b border-line px-4 py-3.5 text-left last:border-0 hover:bg-soft ${t === active ? 'bg-soft shadow-[inset_3px_0_0_var(--color-ink)]' : ''}`}>
                    <span className="truncate font-mono text-[15px] font-semibold">{t.name}</span>
                    <span className="row-span-2 flex flex-col justify-center text-right text-[13px] text-faint">
                      <b className="text-[15px] tabular-nums text-ink">{t.times_used}×</b>{r === null ? 'unused' : `${r}% ok`}
                    </span>
                    <span className="truncate text-sm text-muted">{t.description}</span>
                    <span className="col-span-2 mt-1.5 flex gap-1.5 text-xs">
                      <span className="rounded-full border border-line bg-soft px-2 py-px text-muted">{t.library === 'live' ? 'Live' : 'Benchmark'}</span>
                      {version(t.name) > 1 && <span className="rounded-full border border-line bg-soft px-2 py-px text-muted">v{version(t.name)}</span>}
                      {replaced && <span className="rounded-full border border-brick/35 bg-brick-soft px-2 py-px text-brick">Replaced</span>}
                      {t.retired && <span className="rounded-full border border-brick/35 bg-brick-soft px-2 py-px text-brick">Retired</span>}
                      {!t.source_task_id && <span className="rounded-full border border-line bg-soft px-2 py-px text-muted">Imported</span>}
                    </span>
                  </button>
                )
              })}
            </div>
            {active && <Detail tool={active} all={data} />}
          </div>
        </>
      )}
    </>
  )
}
