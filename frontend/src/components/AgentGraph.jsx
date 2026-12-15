// The agent's real LangGraph, drawn as a fixed flowchart: nodes and edges come from /api/graph,
// so the picture always matches the code.
import { useFetch } from '../api'

const W = 150
const H = 54
// layout only; which nodes and edges exist comes from the backend
const POS = {
  __start__: [10, 60], search_skills: [120, 60], attempt: [340, 60], verify: [560, 60],
  finish_solved: [790, 60], __end__: [1040, 60],
  save_skill: [120, 250], review_tool: [340, 250], test_tool: [560, 250], write_tool: [780, 250],
  finish_unsolved: [1000, 250],
}
const SMALL = new Set(['__start__', '__end__'])
const LABEL = {
  __start__: ['Start', ''], __end__: ['End', ''],
  search_skills: ['Search library', 'meaning × success rate'], attempt: ['Try a tool', 'one tool or a chain'],
  verify: ['Check the answer', 'exact match or judge'], finish_solved: ['Solved', 'answer returned'],
  write_tool: ['Write / repair tool', 'code + pytest tests'], test_tool: ['Run the tests', 'in Docker, no network'],
  review_tool: ['Critic review', '+ old tasks still pass'], save_skill: ['Save to library', 'reused next time'],
  finish_unsolved: ['Unsolved', 'out of tries'],
}
const EDGE_LABEL = {
  'verify>finish_solved': 'correct', 'verify>write_tool': 'wrong or no tool', 'test_tool>review_tool': 'tests pass',
  'review_tool>save_skill': 'approved', 'save_skill>search_skills': 'retry with it',
  'test_tool>write_tool': 'tests fail: rewrite', 'review_tool>write_tool': 'rejected: rewrite',
}
const size = (id) => (SMALL.has(id) ? [70, 36] : [W, H])
const center = (id) => {
  const [x, y] = POS[id]
  const [w, h] = size(id)
  return [x + w / 2, y + h / 2]
}

function edgePath(s, t) {
  const [sx, sy] = POS[s]
  const [tx, ty] = POS[t]
  const [sw, sh] = size(s)
  const [tw, th] = size(t)
  const key = `${s}>${t}`
  const under = { 'test_tool>write_tool': 46, 'review_tool>write_tool': 74, 'test_tool>finish_unsolved': 98, 'review_tool>finish_unsolved': 118 }
  if (under[key]) { // loops and give-ups along row 2 go underneath, so they never cross a box
    const depth = under[key]
    const x1 = sx + sw / 2
    const x2 = tx + tw / 2
    return { d: `M${x1},${sy + sh} C${x1},${sy + sh + depth} ${x2},${ty + th + depth} ${x2},${ty + th}`, lx: (x1 + x2) / 2, ly: sy + sh + depth * 0.75 + 4 }
  }
  if (sy === ty) { // same row: left to right or right to left
    const forward = tx > sx
    const x1 = forward ? sx + sw : sx
    const x2 = forward ? tx : tx + tw
    const y = sy + sh / 2
    return { d: `M${x1},${y} L${x2},${y}`, lx: (x1 + x2) / 2, ly: y - 8 }
  }
  if (sx === tx || Math.abs(center(s)[0] - center(t)[0]) < 2) { // straight up or down
    const x = center(s)[0]
    const up = ty < sy
    const y1 = up ? sy : sy + sh
    const y2 = up ? ty + th : ty
    return { d: `M${x},${y1} L${x},${y2}`, lx: x + 8, ly: (y1 + y2) / 2, anchor: 'start' }
  }
  const [x1, y1] = [center(s)[0], sy + sh] // diagonal down to the next row
  const [x2, y2] = [center(t)[0], ty]
  const my = (y1 + y2) / 2
  return { d: `M${x1},${y1} C${x1},${my} ${x2},${my} ${x2},${y2}`, lx: (x1 + x2) / 2 + 6, ly: my - 4, anchor: 'start' }
}

const NODE_TONE = { finish_solved: 'var(--color-ok)', finish_unsolved: 'var(--color-red-600)' }

function Graph({ graph }) {
  const edges = graph.edges.filter((e) => POS[e.source] && POS[e.target])
  return (
    <svg viewBox="0 0 1160 420" className="h-auto w-full min-w-[760px]" role="img"
      aria-label="The agent's graph: search, try a tool, check; if wrong, write, test, review and save a tool, then retry">
      <defs>
        <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--color-muted)" />
        </marker>
      </defs>
      {edges.map((e) => {
        const key = `${e.source}>${e.target}`
        const p = edgePath(e.source, e.target)
        const giveUp = e.target === 'finish_unsolved'
        return (
          <g key={key}>
            <path d={p.d} fill="none" stroke={giveUp ? 'var(--color-faint)' : 'var(--color-muted)'} strokeWidth="1.6"
              strokeDasharray={giveUp ? '4 4' : undefined} markerEnd="url(#arrow)" opacity={giveUp ? 0.7 : 1} />
            {EDGE_LABEL[key] && (
              <text x={p.lx} y={p.ly} textAnchor={p.anchor ?? 'middle'} fontSize="11.5" fill="var(--color-muted)">{EDGE_LABEL[key]}</text>
            )}
          </g>
        )
      })}
      {graph.nodes.filter((n) => POS[n]).map((n) => {
        const [x, y] = POS[n]
        const [w, h] = size(n)
        const [title, sub] = LABEL[n] ?? [n, '']
        return (
          <g key={n}>
            <rect x={x} y={y} width={w} height={h} rx={SMALL.has(n) ? h / 2 : 12} fill="var(--color-panel)"
              stroke={NODE_TONE[n] ?? 'var(--color-line)'} strokeWidth="1.5" />
            <text x={x + w / 2} y={y + (sub ? 22 : h / 2 + 4.5)} textAnchor="middle" fontSize="13.5" fontWeight="600"
              fill="var(--color-ink)">{title}</text>
            {sub && <text x={x + w / 2} y={y + 39} textAnchor="middle" fontSize="11" fill="var(--color-muted)">{sub}</text>}
          </g>
        )
      })}
    </svg>
  )
}

export default function AgentGraph() {
  const graph = useFetch('/api/graph', 0).data
  if (!graph) return <div className="h-64 animate-pulse rounded-2xl bg-soft" />
  return (
    <div className="rounded-2xl border border-line bg-panel p-5">
      <div className="overflow-x-auto"><Graph graph={graph} /></div>
      <div className="mt-3 flex flex-wrap gap-x-6 gap-y-1 border-t border-line pt-3 text-[13px] text-muted">
        <span><b className="font-semibold text-ink">Top row:</b> a saved tool fits, so it is reused (1 LLM call)</span>
        <span><b className="font-semibold text-ink">Bottom row:</b> the learning loop, write → test → review → save</span>
        <span><span className="inline-block w-5 border-t border-dashed border-faint align-middle" /> out of tries</span>
      </div>
    </div>
  )
}
