import { useFetch } from '../api'
import { Output } from '../chat/Result'
import Steps from '../chat/Steps'
import { buildSteps, leadSentence } from '../chat/timeline'
import { Card, ErrorBox, Icon, JsonValue, Loading, OutcomeChip, fmtSeconds } from '../ui'

const MAX_ATTEMPTS = 3

function Fact({ label, value, hint }) {
  return (
    <div className="flex items-baseline justify-between gap-3 py-2.5">
      <dt className="text-sm text-muted">{label}</dt>
      <dd className="text-right">
        <span className="font-semibold tabular-nums text-ink">{value}</span>
        {hint && <span className="block text-xs text-faint">{hint}</span>}
      </dd>
    </div>
  )
}

function ToolLinks({ label, names, cls }) {
  return (
    <div>
      <div className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-faint">{label}</div>
      {names.length === 0 ? <span className="text-sm text-faint">none</span> : (
        <div className="flex flex-wrap gap-1.5">
          {names.map((n) => (
            <a key={n} href={`#/tools/live/${n}`} className={`max-w-full truncate rounded-full px-2.5 py-1 font-mono text-xs hover:underline ${cls}`}>{n}</a>
          ))}
        </div>
      )}
    </div>
  )
}

function CheckNote({ task }) {
  if (task.status !== 'solved') return <span className="text-red-700">The answer did not pass the check.</span>
  if (task.expected === null) {
    return <span className="text-muted">{task.mode === 'workspace'
      ? 'No expected value given, so the answer was not checked.'
      : 'No expected value given, so an LLM judged the answer.'}</span>
  }
  return <span className="inline-flex items-center gap-1 text-ok"><Icon name="check" className="h-4 w-4" />Matches the expected value exactly.</span>
}

export default function TaskDetail({ id, refresh }) {
  const { data, error } = useFetch(`/api/tasks/${id}`, refresh)
  if (error) return <ErrorBox message={`Task #${id} could not be loaded (${error}).`} />
  if (!data) return <Loading />

  const cached = data.llm_calls - data.real_calls
  const sandbox = data.mode === 'workspace'
  const repairedFrom = data.events.findLast((e) => e.type === 'skill_saved')?.data.repaired_from ?? null
  const chain = data.events.findLast((e) => e.type === 'attempt_result' && e.data.ok)?.data.chain?.map((c) => c.skill) ?? []
  // the tasks table has no message column: take it from the last outcome event
  const message = data.events.findLast((e) => ['unsolved', 'error', 'verify_fail', 'solved'].includes(e.type))?.message ?? ''
  return (
    <>
      <a href="#/tasks" className="mb-4 inline-flex items-center gap-1 text-sm text-muted hover:text-ink">
        <Icon name="arrow" className="h-3 w-3 rotate-180" /> All tasks
      </a>

      <header className="mb-6">
        <div className="mb-3 flex flex-wrap items-center gap-2 text-sm text-faint">
          <OutcomeChip task={data} link />
          <span>Task #{data.id}</span>
          <span>·</span>
          <span>{new Date(data.created_at * 1000).toLocaleString()}</span>
        </div>
        <h1 className="max-w-3xl text-2xl font-semibold leading-snug tracking-tight text-ink">{data.task}</h1>
      </header>

      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_300px]">
        <div className="min-w-0 space-y-6">
          <Card title="Answer">
            <Output value={data.result} />
            <div className="mt-4 border-t border-line pt-3 text-sm"><CheckNote task={data} /></div>
            {data.expected !== null && (
              <details className="mt-2 text-sm">
                <summary className="cursor-pointer text-muted hover:text-ink">Show expected value</summary>
                <div className="mt-2"><JsonValue value={data.expected} /></div>
              </details>
            )}
          </Card>

          <Card title="What the agent did">
            <p className="-mt-2 mb-4 text-sm text-muted">
              {leadSentence({ ...data, message, chain, repaired_from: repairedFrom, output: data.result })} Click a step for details.
            </p>
            <Steps steps={buildSteps(data.events)} />
          </Card>
        </div>

        <aside className="space-y-6 lg:sticky lg:top-6">
          <Card title="Run">
            <dl className="-my-2.5 divide-y divide-line">
              <Fact label="Time" value={fmtSeconds(data.duration_ms)} />
              {sandbox
                ? <Fact label="Steps" value={data.attempts} hint="one LLM decision each" />
                : <Fact label="Attempts" value={`${data.attempts} of ${MAX_ATTEMPTS}`} />}
              <Fact label="LLM calls" value={data.llm_calls} hint={cached ? `${data.real_calls} real · ${cached} cached` : null} />
              <Fact label="Steps logged" value={data.events.length} />
            </dl>
          </Card>

          {!sandbox && <Card title="Tools">
            <div className="space-y-4">
              <ToolLinks label="Learned" names={data.skill_created ? [data.skill_created] : []} cls="bg-brick-soft text-brick" />
              <ToolLinks label="Used" names={data.skills_used} cls="bg-soft text-ink" />
            </div>
          </Card>}

          <Card title="Input">
            {data.input === null || data.input === ''
              ? <p className="text-sm text-faint">{sandbox ? 'No input file. The agent worked from the task text.' : 'The task text itself was the input.'}</p>
              : <JsonValue value={data.input} />}
          </Card>
        </aside>
      </div>
    </>
  )
}
