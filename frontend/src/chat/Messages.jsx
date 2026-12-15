import { Icon, fmtSeconds } from '../ui'
import Result from './Result'
import Steps from './Steps'
import { buildSteps, leadSentence } from './timeline'

const asText = (v) => (typeof v === 'string' ? v : JSON.stringify(v, null, 2))

function Attachment({ icon, label, hint, value }) {
  return (
    <details className="max-w-full rounded-xl border border-line bg-panel text-sm">
      <summary className="flex min-h-9 cursor-pointer items-center gap-1.5 px-3 text-muted">
        <Icon name={icon} className="h-3.5 w-3.5" /><b className="font-medium text-ink">{label}</b>{hint}
      </summary>
      <pre className="m-0 max-h-52 overflow-auto whitespace-pre-wrap break-words border-t border-line p-3 font-mono text-[13px]">{asText(value)}</pre>
    </details>
  )
}

export function UserMessage({ request }) {
  const lines = request.input === null ? 0 : asText(request.input).split('\n').length
  return (
    <div className="flex max-w-[min(560px,88%)] flex-col items-end gap-1.5 self-end">
      <div className="whitespace-pre-wrap rounded-[20px_20px_6px_20px] bg-soft px-4 py-3">{request.task}</div>
      {(request.input !== null || request.expected !== null) && (
        <div className="flex flex-wrap justify-end gap-1.5">
          {request.input !== null && <Attachment icon="file" label="Input" hint={`${lines} line${lines > 1 ? 's' : ''}`} value={request.input} />}
          {request.expected !== null && <Attachment icon="check" label="Expected answer" value={request.expected} />}
        </div>
      )}
    </div>
  )
}

export function AgentAvatar() {
  return (
    <span className="grid h-8 w-8 shrink-0 place-items-center rounded-[9px] bg-ink text-paper">
      <Icon name="bolt" className="h-4 w-4" />
    </span>
  )
}

export function AgentMessage({ run }) {
  const { events, result, error } = run
  const live = !result && !error
  const steps = buildSteps(events)
  return (
    <div className="grid grid-cols-[32px_minmax(0,1fr)] gap-3.5">
      <AgentAvatar />
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
          <b className="font-semibold">Agent</b>
          {live && <span className="text-sm text-faint">working · step {Math.max(steps.length, 1)}</span>}
          {result && (
            <span className="text-sm text-faint">
              {result.mode === 'chat' ? 'Chat · ' : <>{result.mode === 'workspace' && 'Sandbox · '}{result.attempts} {result.mode === 'workspace' ? 'step' : 'attempt'}{result.attempts === 1 ? '' : 's'} · </>}{result.llm_calls} LLM call{result.llm_calls === 1 ? '' : 's'} · {fmtSeconds(result.duration_ms)}
            </span>
          )}
          {result?.skill_created && (
            <span className="inline-flex items-center gap-1.5 text-sm font-medium text-brick">
              <span className="h-[7px] w-[7px] rounded-full bg-current" />Learned {result.skill_created}
            </span>
          )}
        </div>

        {result && <p className="m-0 whitespace-pre-wrap">{leadSentence(result)}</p>}
        {error && <p className="m-0 text-red-600">{error}</p>}

        {steps.length > 0 && (
          <details className="group/proc" open={live || undefined}>
            <summary className="inline-flex min-h-9 cursor-pointer items-center gap-2 rounded-xl border border-line px-3 text-sm text-muted hover:border-faint hover:text-ink">
              <Icon name="chevron" className="h-3.5 w-3.5 transition-transform group-open/proc:rotate-90" />
              {live ? `Working · ${steps.length} step${steps.length > 1 ? 's' : ''}` : `Worked for ${result ? fmtSeconds(result.duration_ms) : '…'} · ${steps.length} step${steps.length === 1 ? '' : 's'}`}
            </summary>
            <div className="mt-3.5"><Steps steps={steps} live={live} /></div>
          </details>
        )}

        {result?.status === 'solved' && result.mode !== 'chat' && <Result result={result} />}
      </div>
    </div>
  )
}
