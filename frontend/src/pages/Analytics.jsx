import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useFetch } from '../api'
import { AXIS_PROPS, BAR_RADIUS, GRID, SERIES, TOOLTIP_PROPS, pct } from '../charts'
import { ButtonLink, Card, Empty, ErrorBox, Loading, PageHeader, StatTile } from '../ui'

const X_LABEL = { value: 'Task number', position: 'insideBottom', offset: -4, fill: '#666666', fontSize: 12 }
const MARGIN = { top: 8, right: 16, bottom: 12, left: 0 }

function ChartCard({ title, subtitle, children }) {
  return (
    <Card title={title}>
      <p className="-mt-3 mb-3 text-xs text-slate-500">{subtitle}</p>
      <div className="h-60"><ResponsiveContainer width="100%" height="100%">{children}</ResponsiveContainer></div>
    </Card>
  )
}

function TaskBars({ data, dataKey, name, max }) {
  return (
    <BarChart data={data} margin={MARGIN}>
      <CartesianGrid stroke={GRID} vertical={false} />
      <XAxis dataKey="index" {...AXIS_PROPS} label={X_LABEL} />
      <YAxis allowDecimals={false} domain={[0, max ?? 'auto']} {...AXIS_PROPS} />
      <Tooltip {...TOOLTIP_PROPS} labelFormatter={(l) => `Task ${l}`} formatter={(v, _n, item) => [`${v} (${item.payload.status})`, name]} />
      <Bar dataKey={dataKey} fill={SERIES.single} radius={BAR_RADIUS} maxBarSize={32} isAnimationActive={false} />
    </BarChart>
  )
}

export default function Analytics({ refresh }) {
  const stats = useFetch('/api/stats', refresh)
  const skills = useFetch('/api/skills', refresh)
  if (stats.error || skills.error) return <ErrorBox message={`Could not load analytics: ${stats.error || skills.error}`} />
  if (!stats.data || !skills.data) return <Loading />
  const data = stats.data
  if (data.length === 0) {
    return (
      <>
        <PageHeader title="Analytics" />
        <Empty icon="chart" title="Nothing to chart yet" action={<ButtonLink href="#/run">Run a task</ButtonLink>} />
      </>
    )
  }

  const half = Math.ceil(data.length / 2)
  const avg = (rows) => (rows.length ? rows.reduce((s, r) => s + r.llm_calls, 0) / rows.length : 0)
  const firstHalf = avg(data.slice(0, half))
  const secondHalf = avg(data.slice(half))
  const usage = [...skills.data].sort((a, b) => b.times_used - a.times_used).slice(0, 8)

  return (
    <>
      <PageHeader title="Analytics" subtitle="Is the agent getting better as its skill library grows?" />
      <div className="space-y-6">
        <div className="grid gap-4 sm:grid-cols-3">
          <StatTile label="Rolling success (last 5)" value={pct(data.at(-1).rolling_success)} icon="check" tone="green" />
          <StatTile label="Avg LLM calls, first half" value={firstHalf.toFixed(2)} icon="bolt" tone="amber"
            hint={`tasks 1–${half}`} />
          <StatTile label="Avg LLM calls, second half" value={data.length > 1 ? secondHalf.toFixed(2) : '–'} icon="bolt" tone="amber"
            hint={data.length > 1 ? `tasks ${half + 1}–${data.length}` : 'needs more tasks'} />
        </div>

        <ChartCard title="Rolling success rate" subtitle="Share of the last 5 tasks that were solved">
          <LineChart data={data} margin={MARGIN}>
            <CartesianGrid stroke={GRID} vertical={false} />
            <XAxis dataKey="index" {...AXIS_PROPS} label={X_LABEL} />
            <YAxis domain={[0, 1]} tickFormatter={pct} {...AXIS_PROPS} />
            <Tooltip {...TOOLTIP_PROPS} formatter={(v) => [pct(v), 'Success rate']} labelFormatter={(l) => `Task ${l}`} />
            <Line type="monotone" dataKey="rolling_success" stroke={SERIES.single} strokeWidth={2} dot={{ r: 4 }} activeDot={{ r: 6 }} isAnimationActive={false} />
          </LineChart>
        </ChartCard>

        <div className="grid gap-6 xl:grid-cols-2">
          <ChartCard title="Attempts per task" subtitle="1 attempt = solved straight away with an existing skill">
            <TaskBars data={data} dataKey="attempts" name="Attempts" max={3} />
          </ChartCard>
          <ChartCard title="LLM calls per task" subtitle="Writing a tool costs calls; reusing one costs about 1">
            <TaskBars data={data} dataKey="llm_calls" name="LLM calls" />
          </ChartCard>
        </div>

        {usage.length > 0 && (
          <ChartCard title="Skill usage" subtitle="How often each skill was called (top 8)">
            <BarChart data={usage} layout="vertical" margin={{ top: 0, right: 16, bottom: 0, left: 8 }}>
              <CartesianGrid stroke={GRID} horizontal={false} />
              <XAxis type="number" allowDecimals={false} {...AXIS_PROPS} />
              <YAxis type="category" dataKey="name" width={190} {...AXIS_PROPS} tick={{ fill: '#666666', fontSize: 11, fontFamily: 'monospace' }} />
              <Tooltip {...TOOLTIP_PROPS} formatter={(v) => [v, 'Times used']} />
              <Bar dataKey="times_used" fill={SERIES.single} radius={[0, 4, 4, 0]} maxBarSize={22} isAnimationActive={false} />
            </BarChart>
          </ChartCard>
        )}
      </div>
    </>
  )
}
