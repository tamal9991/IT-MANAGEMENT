import { useFetch } from '../api'
import AgentGraph from '../components/AgentGraph'
import { Icon, fmtSeconds, outcome } from '../ui'

const avg = (list) => (list.length ? list.reduce((s, t) => s + t.duration_ms, 0) / list.length : 0)

/** Learned vs reused timing from real tasks: the "it gets faster" number. */
function speedup(tasks) {
  const learned = tasks.filter((t) => outcome(t).key === 'learned')
  const reused = tasks.filter((t) => outcome(t).key === 'reused')
  if (!learned.length || !reused.length) return null
  return { learn: avg(learned), reuse: avg(reused), times: avg(learned) / Math.max(avg(reused), 1) }
}

function Hero({ health, sandbox, quota, tools }) {
  const q = quota?.free_model_daily_requests
  const rows = [
    ['Model', health ? health.model : '…', health ? 'ok' : 'idle'],
    ['Docker sandbox', sandbox ? (sandbox.on ? 'On · no network' : 'Off') : '…', sandbox ? (sandbox.on ? 'ok' : 'bad') : 'idle'],
    ['Tools learned', tools ? `${tools.length} in the library` : '…', 'ok'],
    ['Free quota today', q ? `${q.remaining} / ${q.limit} calls left` : '…', q ? 'ok' : 'idle'],
  ]
  const dot = { ok: 'bg-ok', bad: 'bg-red-600', idle: 'bg-faint' }
  return (
    <section className="grid items-center gap-10 pb-4 pt-6 lg:grid-cols-[minmax(0,1.25fr)_minmax(320px,0.75fr)]">
      <div>
        <span className="inline-flex items-center gap-2 rounded-full border border-line bg-panel px-3 py-1 text-[13px] text-muted">
          <span className="h-1.5 w-1.5 rounded-full bg-glow" />
          Self-improving AI agent · LangGraph + Docker
        </span>
        <h1 className="mt-5 text-[clamp(34px,5.2vw,60px)] font-bold leading-[1.04] tracking-tight">
          An IT &amp; security agent that <span className="text-gradient">learns from every task</span>
        </h1>
        <p className="mt-5 max-w-[34em] text-[17px] text-muted">
          When no saved tool fits a job, it writes one in Python, tests it in a sandbox, has it reviewed and
          keeps it. Next time the same kind of job takes one call and a few seconds.
        </p>
        <div className="mt-7 flex flex-wrap gap-3">
          <a href="#/chat" className="bg-accent-gradient glow-ring inline-flex h-12 items-center gap-2 rounded-xl px-6 font-semibold text-on-accent transition hover:brightness-110">
            Start a task <Icon name="arrow" className="h-4 w-4" />
          </a>
          <a href="#/tools" className="inline-flex h-12 items-center gap-2 rounded-xl border border-line bg-panel px-5 font-semibold text-ink hover:bg-soft">
            <Icon name="wrench" className="h-4 w-4" />Browse tools
          </a>
          <a href="#/benchmark" className="inline-flex h-12 items-center gap-2 rounded-xl border border-line bg-panel px-5 font-semibold text-ink hover:bg-soft">
            <Icon name="trophy" className="h-4 w-4" />See the proof
          </a>
        </div>
      </div>
      <div className="glow-ring rounded-2xl border border-line bg-panel p-5">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="m-0 text-[15px] font-semibold">System status</h2>
          <a href="#/settings" className="text-[13px] text-muted hover:text-ink">Settings →</a>
        </div>
        <dl className="m-0 divide-y divide-line">
          {rows.map(([label, value, state]) => (
            <div key={label} className="flex items-center gap-3 py-3">
              <span className={`h-2 w-2 shrink-0 rounded-full ${dot[state]}`} />
              <dt className="text-sm text-muted">{label}</dt>
              <dd className="m-0 ml-auto truncate text-right font-mono text-[13px] text-ink">{value}</dd>
            </div>
          ))}
        </dl>
      </div>
    </section>
  )
}

function Stat({ icon, label, value, hint }) {
  return (
    <div className="rounded-2xl border border-line bg-panel p-5">
      <div className="flex items-center gap-2 text-sm text-muted">
        <span className="grid h-8 w-8 place-items-center rounded-lg bg-brick-soft text-brick"><Icon name={icon} className="h-4 w-4" /></span>
        {label}
      </div>
      <div className="mt-3 font-display text-[32px] font-bold leading-none tabular-nums">{value}</div>
      {hint && <div className="mt-2 text-[13px] text-faint">{hint}</div>}
    </div>
  )
}

function Stats({ tasks, tools, bench }) {
  const solved = tasks.filter((t) => t.status === 'solved').length
  const learned = tasks.filter((t) => outcome(t).key === 'learned').length
  const fast = speedup(tasks)
  const cold = bench?.totals?.cold
  const trained = bench?.totals?.trained
  return (
    <section className="mt-12">
      <h2 className="mb-4 text-2xl font-bold">Live numbers</h2>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat icon="wrench" label="Tools in the library" value={tools.length}
          hint={`each one tested in Docker before it was saved · ${learned} learned so far in total`} />
        <Stat icon="check" label="Tasks solved" value={`${solved}/${tasks.length}`}
          hint={tasks.length ? `${Math.round((solved / tasks.length) * 100)}% success rate` : 'run a task to start'} />
        <Stat icon="bolt" label="Faster on reuse" value={fast ? `${fast.times.toFixed(1)}×` : '–'}
          hint={fast ? `learn ${fmtSeconds(fast.learn)} → reuse ${fmtSeconds(fast.reuse)}` : 'appears after a tool is reused'} />
        <Stat icon="trophy" label="Benchmark (15 unseen tasks)"
          value={cold?.tasks && trained?.tasks ? `${cold.avg_llm_calls.toFixed(1)} → ${trained.avg_llm_calls.toFixed(1)}` : '–'}
          hint={cold?.tasks && trained?.tasks
            ? `LLM calls per task, empty vs trained library · ${fmtSeconds(cold.avg_ms)} → ${fmtSeconds(trained.avg_ms)}`
            : 'run the benchmark to fill this in'} />
      </div>
    </section>
  )
}

function Step({ icon, title, text, tone = '' }) {
  const tones = { '': 'bg-soft text-muted', accent: 'bg-brick-soft text-brick', cyan: 'bg-soft text-glow', ok: 'bg-ok-soft text-ok' }
  return (
    <div className="flex gap-3">
      <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-xl ${tones[tone]}`}><Icon name={icon} className="h-[18px] w-[18px]" /></span>
      <div className="min-w-0">
        <div className="font-semibold leading-snug">{title}</div>
        <div className="text-[13.5px] leading-snug text-muted">{text}</div>
      </div>
    </div>
  )
}

const Down = () => <div className="ml-[17px] h-5 w-px bg-gradient-to-b from-line to-transparent" aria-hidden="true" />

function Lane({ title, badge, accent, children }) {
  return (
    <div className={`flex flex-col rounded-2xl border bg-panel p-5 ${accent ? 'border-brick' : 'border-line'}`}>
      <div className="mb-4 flex items-center gap-2">
        <h3 className="m-0 text-[17px] font-bold">{title}</h3>
        {badge && <span className="rounded-full bg-brick-soft px-2.5 py-0.5 text-[12px] font-semibold text-brick">{badge}</span>}
      </div>
      {children}
    </div>
  )
}

function HowItWorks() {
  return (
    <section className="mt-14">
      <h2 className="mb-1 text-2xl font-bold">How it works</h2>
      <p className="mb-6 text-muted">Every message takes one of three paths. The middle one is where the agent improves itself.</p>

      <div className="mb-5 grid items-center gap-3 md:grid-cols-[1fr_auto_1fr]">
        <div className="rounded-2xl border border-line bg-panel p-4">
          <Step icon="chat" title="You ask" text="A question, or a job with a log, code or data attached" />
        </div>
        <Icon name="arrow" className="mx-auto hidden h-5 w-5 text-faint md:block" />
        <div className="rounded-2xl border border-line bg-panel p-4">
          <Step icon="route" tone="cyan" title="Auto-route" text="One LLM call picks the path: chat, tool or sandbox" />
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-[0.8fr_1.4fr_1fr]">
        <Lane title="Chat">
          <Step icon="chat" title="Answer directly" text="Greetings and questions about the agent. One call, nothing stored." />
        </Lane>

        <Lane title="Tool" badge="learning loop" accent>
          <Step icon="search" tone="accent" title="Search the library" text="Ranked by meaning × past success rate" />
          <Down />
          <Step icon="repeat" tone="ok" title="Found: reuse it (or chain 2–3)" text="One call, a few seconds, no new code" />
          <Down />
          <Step icon="code" tone="accent" title="Not found: write a tool + tests" text="Never sees the expected answer" />
          <Down />
          <Step icon="flask" tone="accent" title="Run the tests in Docker" text="No network, nothing touches your computer" />
          <Down />
          <Step icon="shield" tone="accent" title="Critic review" text="A second LLM checks the code; a fix must still pass old tasks" />
          <Down />
          <Step icon="save" tone="ok" title="Save, and repair if it ever fails" text="Broken tools are fixed as v2, v3…" />
        </Lane>

        <Lane title="Sandbox">
          <Step icon="terminal" tone="cyan" title="Shell, files, tests" text="Writes and runs code in its own Linux box" />
          <Down />
          <Step icon="globe" tone="cyan" title="Fetch the web" text="Only sites you name; private addresses blocked" />
          <Down />
          <Step icon="save" tone="cyan" title="Install packages" text="From an allowlist (pyyaml, pandas…)" />
          <Down />
          <Step icon="shield" tone="cyan" title="Thrown away after" text="In-memory disk, 512 MB, not root" />
        </Lane>
      </div>
    </section>
  )
}

export default function Home({ refresh }) {
  const health = useFetch('/api/health', refresh).data
  const sandbox = useFetch('/api/sandbox', refresh).data
  const quota = useFetch('/api/quota', refresh).data
  const tools = useFetch('/api/tools?library=live', refresh).data
  const tasks = useFetch('/api/tasks?limit=1000', refresh).data
  const bench = useFetch('/api/benchmark', refresh).data
  return (
    <div className="pb-10">
      <Hero health={health} sandbox={sandbox} quota={quota} tools={tools} />
      <Stats tasks={tasks ?? []} tools={tools ?? []} bench={bench} />
      <HowItWorks />
      <section className="mt-14">
        <h2 className="mb-1 text-2xl font-bold">The tool workflow</h2>
        <p className="mb-6 text-muted">
          The agent's actual LangGraph, read from the backend: every step and every branch the Tool path can take.
        </p>
        <AgentGraph />
      </section>
    </div>
  )
}
