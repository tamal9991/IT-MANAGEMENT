import { useState } from 'react'
import { Icon, JsonValue } from '../ui'

const isPair = (x) => Array.isArray(x) && x.length === 2 && x.every((v) => typeof v !== 'object' || v === null)

// Pick the clearest way to show the agent's output: bars for counts, a table for pairs/dicts.
export function Output({ value }) {
  if (value && typeof value === 'object' && !Array.isArray(value)) {
    const entries = Object.entries(value)
    if (entries.length && entries.every(([, v]) => typeof v === 'number')) {
      const max = Math.max(...entries.map(([, v]) => v), 1)
      return (
        <table className="w-full border-collapse text-[15px]">
          <tbody>
            {entries.map(([k, v]) => (
              <tr key={k} className="border-b border-line last:border-0">
                <td className="whitespace-nowrap py-2 pr-3 font-mono text-sm">{k}</td>
                <td className="w-[45%] py-2 pr-3"><div className="h-2 rounded-full bg-brick/85" style={{ width: `${(v / max) * 100}%` }} /></td>
                <td className="py-2 text-right font-semibold tabular-nums">{v}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )
    }
    if (entries.length && entries.every(([, v]) => typeof v !== 'object' || v === null)) {
      return <Table rows={entries} />
    }
  }
  if (Array.isArray(value) && value.length && value.every(isPair)) return <Table rows={value} />
  if (Array.isArray(value) && value.length && value.every((v) => typeof v === 'string')) {
    return <ul className="m-0 list-none p-0">{value.map((v, i) => <li key={i} className="border-b border-line py-2 font-mono text-sm last:border-0">{v}</li>)}</ul>
  }
  if (typeof value === 'string' && value.length < 300 && !value.includes('\n')) return <p className="m-0 text-[15px]">{value}</p>
  return <JsonValue value={value} />
}

function Table({ rows }) {
  return (
    <table className="w-full border-collapse text-[15px]">
      <tbody>
        {rows.map(([a, b], i) => (
          <tr key={i} className="border-b border-line last:border-0">
            <td className="py-2 pr-4 font-mono text-sm text-muted">{String(a)}</td>
            <td className="py-2 font-medium">{String(b)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

const BTN = 'inline-flex min-h-9 items-center gap-1.5 rounded-xl border border-line bg-panel px-3 text-sm text-ink hover:border-faint'

export default function Result({ result }) {
  const [copied, setCopied] = useState(false)
  const tool = result.skill_created ?? result.skills_used?.at(-1)
  async function copy() {
    await navigator.clipboard.writeText(JSON.stringify(result.output, null, 2))
    setCopied(true)
  }
  return (
    <div className="rounded-2xl border border-line bg-panel px-4 py-4 sm:px-5">
      <h3 className="mb-2.5 mt-0 flex items-center gap-2 text-[15px] font-semibold">
        <Icon name="check" className="h-4 w-4 text-ok" />Result
      </h3>
      <div className="overflow-x-auto"><Output value={result.output} /></div>
      <div className="mt-3.5 flex flex-wrap gap-2">
        <button type="button" onClick={copy} className={BTN}>{copied ? 'Copied' : 'Copy JSON'}</button>
        {tool && <a className={BTN} href={`#/tools/live/${tool}`}>Open {tool}</a>}
        <a className={BTN} href={`#/tasks/${result.task_id}`}>Task details</a>
      </div>
    </div>
  )
}
