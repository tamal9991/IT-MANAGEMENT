import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useFetch } from '../api'
import { AXIS_PROPS, BAR_RADIUS, GRID, SERIES, TOOLTIP_PROPS, pct } from '../charts'
import { Card, Empty, ErrorBox, Loading, PageHeader } from '../ui'

const HEADER = (
  <PageHeader title="Benchmark"
    subtitle="Same 15 unseen eval tasks, two agents: cold starts from an empty library every time; trained first learns from 10 training tasks." />
)

const METRICS = {
  llm_calls: { label: 'LLM calls', get: (r) => r.llm_calls },
  attempts: { label: 'Attempts', get: (r) => r.attempts },
  seconds: { label: 'Time (s)', get: (r) => +(r.duration_ms / 1000).toFixed(1) },
}

const TILES = [
  { key: 'success_rate', label: 'Success rate', fmt: pct },
  { key: 'avg_attempts', label: 'Avg attempts', fmt: (v) => v.toFixed(2) },
  { key: 'avg_llm_calls', label: 'Avg LLM calls', fmt: (v) => v.toFixed(2) },
  { key: 'avg_ms', label: 'Avg time', fmt: (v) => `${(v / 1000).toFixed(1)} s` },
]

function Tile({ label, cold, trained, fmt }) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="text-xs text-slate-500">{label}</div>
      <div className="mt-1 flex items-baseline gap-3">
        <span className="flex items-center gap-1 text-lg font-semibold">
          <i className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: SERIES.cold }} />{fmt(cold)}
        </span>
        <span className="flex items-center gap-1 text-lg font-semibold">
          <i className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: SERIES.trained }} />{fmt(trained)}
        </span>
      </div>
    </div>
  )
}

function Cell({ r }) {
  if (!r) return <td className="px-2 py-1 text-slate-400" colSpan={3}>–</td>
  return (
    <>
      <td className={`px-2 py-1 ${r.solved ? 'text-green-700' : 'text-red-700'}`}>{r.solved ? '✓ solved' : '✗ failed'}</td>
      <td className="px-2 py-1 text-right tabular-nums">{r.attempts} / {r.llm_calls}</td>
      <td className="px-2 py-1 text-right tabular-nums">{(r.duration_ms / 1000).toFixed(1)}s</td>
    </>
  )
}

export default function Benchmark({ refresh }) {
  const { data, error } = useFetch('/api/benchmark', refresh)
  const [metric, setMetric] = useState('llm_calls')
  if (error) return <ErrorBox message={`Could not load benchmark: ${error}`} />
  if (!data) return <Loading />
  if (!data.cold.length && !data.trained.length) {
    return (
      <>
        {HEADER}
        <Empty icon="trophy" title="No benchmark results yet">
          Run <code className="rounded bg-slate-100 px-1">cd backend && python -m benchmark.run --mode all</code>, then refresh.
        </Empty>
      </>
    )
  }

  // One row per eval task, cold and trained side by side (matched by task key).
  const keys = [...new Set([...data.cold, ...data.trained].map((r) => r.task_key))]
  const byKey = (rows) => Object.fromEntries(rows.map((r) => [r.task_key, r]))
  const cold = byKey(data.cold)
  const trained = byKey(data.trained)
  const m = METRICS[metric]
  const chartData = keys.map((k) => ({
    key: k,
    cold: cold[k] ? m.get(cold[k]) : null,
    trained: trained[k] ? m.get(trained[k]) : null,
  }))

  return (
    <div className="space-y-6">
      {HEADER}
      <div className="flex gap-4 text-xs text-slate-600">
        <span className="flex items-center gap-1"><i className="h-2.5 w-2.5 rounded-sm" style={{ background: SERIES.cold }} />Cold (empty library)</span>
        <span className="flex items-center gap-1"><i className="h-2.5 w-2.5 rounded-sm" style={{ background: SERIES.trained }} />Trained (learned from 10 train tasks)</span>
      </div>
      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        {TILES.map((t) => (
          <Tile key={t.key} label={t.label} fmt={t.fmt}
            cold={data.totals.cold[t.key]} trained={data.totals.trained[t.key]} />
        ))}
      </div>

      <Card>
        <div className="mb-2 flex items-center justify-between">
          <h3 className="font-medium text-slate-800">{m.label} per eval task</h3>
          <div className="flex gap-1">
            {Object.entries(METRICS).map(([k, v]) => (
              <button key={k} onClick={() => setMetric(k)}
                className={`rounded px-2 py-1 text-xs ${metric === k ? 'bg-slate-800 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'}`}>
                {v.label}
              </button>
            ))}
          </div>
        </div>
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 8, right: 8, bottom: 40, left: 0 }} barGap={2}>
              <CartesianGrid stroke={GRID} vertical={false} />
              <XAxis dataKey="key" {...AXIS_PROPS} angle={-40} textAnchor="end" interval={0} />
              <YAxis allowDecimals={metric === 'seconds'} {...AXIS_PROPS} />
              <Tooltip {...TOOLTIP_PROPS} />
              <Legend verticalAlign="top" height={24} />
              <Bar dataKey="cold" name="Cold" fill={SERIES.cold} radius={BAR_RADIUS} isAnimationActive={false} />
              <Bar dataKey="trained" name="Trained" fill={SERIES.trained} radius={BAR_RADIUS} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>

      <Card title="Per-task results" className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-slate-500">
            <tr className="border-b border-slate-200">
              <th className="px-2 py-1">Task</th>
              <th className="px-2 py-1" colSpan={3}>Cold: result · attempts / LLM calls · time</th>
              <th className="px-2 py-1" colSpan={3}>Trained: result · attempts / LLM calls · time</th>
            </tr>
          </thead>
          <tbody>
            {keys.map((k) => (
              <tr key={k} className="border-b border-slate-100" title={(cold[k] || trained[k]).task}>
                <td className="px-2 py-1 font-mono text-xs">{k}</td>
                <Cell r={cold[k]} />
                <Cell r={trained[k]} />
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  )
}
