import { CodeBlock, Icon, JsonValue, preview } from '../ui'

const TONE = {
  '': 'bg-soft text-muted',
  ok: 'bg-ok-soft text-ok',
  warn: 'bg-warn-soft text-warn',
  fail: 'bg-red-50 text-red-600',
  tool: 'bg-brick-soft text-brick',
}

function Rows({ rows }) {
  return (
    <dl className="grid grid-cols-[8.5em_minmax(0,1fr)] gap-x-3 gap-y-1.5 rounded-xl bg-soft px-3.5 py-3 text-sm">
      {rows.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-faint">{k}</dt>
          <dd className="m-0 break-words font-mono text-[13px] text-ink">{v}</dd>
        </div>
      ))}
    </dl>
  )
}

function Terminal({ text, ok }) {
  return (
    <pre className={`max-h-60 overflow-auto whitespace-pre-wrap rounded-xl border p-3 font-mono text-[13px] ${ok ? 'border-line text-ink' : 'border-red-200 bg-red-50 text-ink'}`}>{text}</pre>
  )
}

function ShellDetail({ d }) {
  const r = d.result
  const out = r && !r.refused ? [r.stdout, r.stderr].filter(Boolean).join('\n') : ''
  return (
    <>
      {d.tool === 'run_shell' && <Terminal text={`$ ${d.args.cmd}`} ok />}
      {d.tool === 'write_file' && <CodeBlock code={d.args.content ?? ''} name={d.args.path} />}
      {d.tool === 'fetch_url' && <Terminal text={`GET ${d.args.url}\n→ /work/${d.args.path ?? ''}`} ok />}
      {r?.refused && <Terminal text={`Refused: ${r.error}`} />}
      {r && !r.refused && (
        <>
          {out && <Terminal text={out} ok={r.exit_code === 0} />}
          <p className="m-0 text-[13px] text-faint">{r.timed_out ? 'Killed after the time limit.' : `Exit code ${r.exit_code}`}</p>
        </>
      )}
    </>
  )
}

function Detail({ s }) {
  const d = s.detail
  switch (s.kind) {
    case 'search':
      return d.matches?.length
        ? (
          <>
            <Rows rows={d.matches.map(([name, dist, rel]) => [
              dist === null ? 'Just written' : `${Math.round((1 - dist) * 100)}% similar`,
              rel === undefined ? name : `${name} · ${Math.round(rel * 100)}% reliable`,
            ])} />
            <p className="m-0 text-[13px] text-faint">Ranked by similarity × reliability (past success rate). Tools that keep failing are retired.</p>
          </>
        )
        : <p className="m-0">Nothing in the library is close enough to this task (distance threshold 0.65), or the close ones were retired.</p>
    case 'attempt':
      if (d.chain?.length && !d.error) {
        return (
          <>
            {d.chain.map((c, i) => (
              <Rows key={i} rows={[[`Step ${i + 1}`, c.skill], ['Arguments', preview(c.kwargs ?? {})], ['Returned', preview(c.output, 400)]]} />
            ))}
            <p className="m-0 text-[13px] text-faint">A chain: "$INPUT" is the input you sent, "$PREV" is the previous step's output.</p>
          </>
        )
      }
      if (d.error && !d.skill) return <p className="m-0">With no matching tool there is nothing to run, so the agent goes straight to writing one.</p>
      return (
        <>
          <Rows rows={[['Tool', d.skill], ['Arguments', preview(d.kwargs ?? {})], ...(d.error ? [['Error', d.error]] : [['Returned', preview(d.output, 600)]])]} />
          <p className="m-0 text-[13px] text-faint">"$INPUT" stands for the input you sent.</p>
        </>
      )
    case 'write':
      return (
        <>
          {d.tool && <Rows rows={[['Name', d.tool.name], ['Signature', d.tool.signature], ['Description', d.tool.description]]} />}
          <p className="m-0 text-[13px] text-faint">{d.repair_of
            ? `Self-repair: the writer got the code of ${d.repair_of}, which gave a wrong answer, and fixed it instead of starting over. It never saw the expected answer.`
            : 'The writer saw the task, a sample of the input and why the last attempt failed. It never saw the expected answer.'}</p>
          {d.tool && <CodeBlock code={d.tool.code} name="tool.py" />}
          {d.error && <Terminal text={d.error} />}
        </>
      )
    case 'test':
      return (
        <>
          {d.tests && <CodeBlock code={d.tests} name="test_tool.py" />}
          {d.output && <Terminal text={`$ python -m pytest -q test_tool.py\n${d.output}`} ok />}
          {d.error && <Terminal text={d.error} />}
          <p className="m-0 text-[13px] text-faint">Fresh temp folder, 10 second limit, no API keys in the environment.</p>
        </>
      )
    case 'review':
      return (
        <>
          {d.issues.length > 0 && <Terminal text={d.issues.map((i) => `✗ ${i}`).join('\n')} />}
          {d.issues.length === 0 && d.critic !== false && <p className="m-0">A second LLM (the critic) read the code and approved it: general, not hard-coded to the sample, does what the task asks. It never sees the expected answer.</p>}
          {d.critic === false && <p className="m-0">The critic is turned off (CRITIC=0 in .env).</p>}
          {d.regression.total > 0 && (
            <>
              <Rows rows={[['Regression', `${d.regression.passed} of ${d.regression.total} past tasks still pass`], ['Replaces', d.regression.of]]} />
              {d.regression.failed?.length > 0 && <Terminal text={d.regression.failed.join('\n')} />}
            </>
          )}
          <p className="m-0 text-[13px] text-faint">A repaired tool must still solve every past task the old version solved, so a fix never breaks what already worked.</p>
        </>
      )
    case 'save':
      return (
        <p className="m-0">
          Stored in SQLite (code and tests) and ChromaDB (search index).{' '}
          <a className="font-medium text-brick hover:underline" href={`#/tools/live/${d.skill}`}>Open {d.skill}</a>
        </p>
      )
    case 'sandbox':
      return <p className="m-0">One container from the <code>itm-sandbox</code> image (Python 3.12 + pytest) for this task: no network, read-only system, 512 MB memory, not root, no API keys. <code>/work</code> is an in-memory disk (256 MB) that is thrown away when the task ends; nothing is written to your computer.</p>
    case 'shell':
      return <ShellDetail d={d} />
    case 'route':
      return <p className="m-0">Auto mode asked the LLM how to handle this message: <b>chat</b> (answer directly), <b>tool</b> (learn or reuse a tested tool) or <b>sandbox</b> (run code and fetch web pages in Docker). Whether input was attached is a hint.</p>
    case 'verify':
      return d.output !== undefined ? <JsonValue value={d.output} /> : null
    default:
      return null
  }
}

function hasDetail(s) {
  if (s.kind === 'note' || s.kind === 'packages') return false
  return s.kind !== 'verify' || s.detail.output !== undefined
}

export default function Steps({ steps, live = false }) {
  return (
    <ol className="m-0 list-none p-0">
      {steps.map((s, i) => {
        const working = live && i === steps.length - 1
        return (
          <li key={i} className="relative pb-1 pl-9 before:absolute before:bottom-0 before:left-[11px] before:top-7 before:w-px before:bg-line last:before:hidden">
            <span className={`absolute left-0 top-1 grid h-6 w-6 place-items-center rounded-full ${TONE[s.tone]}`}>
              {working ? <span className="h-3 w-3 animate-spin rounded-full border-2 border-current border-r-transparent" /> : <Icon name={s.icon} className="h-3.5 w-3.5" />}
            </span>
            <details className="group">
              <summary className={`grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 pb-2.5 pt-1 ${hasDetail(s) && !working ? 'cursor-pointer' : 'pointer-events-none'}`}>
                <span className="text-[15px] font-medium group-hover:underline group-hover:decoration-line group-hover:underline-offset-4">{s.title}</span>
                <span className="text-[13px] tabular-nums text-faint">{!working && s.seconds !== null ? `${s.seconds.toFixed(1)} s` : ''}</span>
                <span className="col-span-2 truncate text-sm text-muted">{working ? 'Working…' : s.sub}</span>
              </summary>
              {hasDetail(s) && !working && <div className="mb-4 flex flex-col gap-2.5 text-sm text-muted"><Detail s={s} /></div>}
            </details>
          </li>
        )
      })}
    </ol>
  )
}
