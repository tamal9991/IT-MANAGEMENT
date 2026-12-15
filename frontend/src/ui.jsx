// Small shared UI pieces used by every page. Plain Tailwind, no component library.
import { useState } from 'react'

// Hand-drawn 24x24 outline icons (stroke = currentColor).
const ICONS = {
  home: 'M3 11l9-7 9 7M5 10v10h5v-6h4v6h5V10',
  play: 'M7 4l13 8-13 8z',
  library: 'M4 4h4v16H4zM10 4h4v16h-4zM16.5 4.5l3.5 1-4 15-3.5-1z',
  history: 'M12 7v5l3 2M3.5 12a8.5 8.5 0 1 0 2.5-6M3 4v4h4',
  chart: 'M4 20V10M10 20V4M16 20v-7M22 20H2',
  trophy: 'M8 4h8v5a4 4 0 0 1-8 0zM8 6H4a3 3 0 0 0 4 4M16 6h4a3 3 0 0 1-4 4M12 13v4M8 21h8M9 17h6',
  settings: 'M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0M16 4v4M10 10v4M18 16v4',
  check: 'M5 12l5 5 9-10',
  x: 'M6 6l12 12M18 6L6 18',
  search: 'M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4',
  copy: 'M9 9h11v11H9zM5 15H4V4h11v1',
  arrow: 'M5 12h14M13 6l6 6-6 6',
  bolt: 'M13 3L5 14h6l-1 7 8-11h-6z',
  spark: 'M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5L18 18M6 18l2.5-2.5M15.5 8.5L18 6',
  chat: 'M4 5h16v11H9l-5 4z',
  wrench: 'M14.7 6.3a4 4 0 0 0-5.4 5.4L4 17v3h3l5.3-5.3a4 4 0 0 0 5.4-5.4l-2.5 2.5-2.4-.6-.6-2.4z',
  plus: 'M12 5v14M5 12h14',
  send: 'M12 19V5M5 12l7-7 7 7',
  file: 'M7 3h7l5 5v13H7zM14 3v5h5',
  clip: 'M21 11l-8.5 8.5a5 5 0 0 1-7-7L14 4a3.5 3.5 0 0 1 5 5l-8.5 8.5a2 2 0 0 1-3-3L15 7',
  code: 'M8 8l-4 4 4 4M16 8l4 4-4 4',
  flask: 'M9 3h6M10 3v6l-5 9a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3',
  save: 'M12 4v11M7 10l5 5 5-5M5 20h14',
  skip: 'M5 12h14M13 6l6 6-6 6',
  chevron: 'M9 6l6 6-6 6',
  route: 'M6 3v6a3 3 0 0 0 3 3h6a3 3 0 0 1 3 3v6M6 21v-6M18 3v4M15 6l3-3 3 3',
  shield: 'M12 3l8 3v6c0 4.5-3.4 8.3-8 9-4.6-.7-8-4.5-8-9V6z',
  repeat: 'M4 12a8 8 0 0 1 14-5.3M20 4v4h-4M20 12a8 8 0 0 1-14 5.3M4 20v-4h4',
  terminal: 'M4 5h16v14H4zM8 10l2.5 2L8 14M13 14h3',
  globe: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM3 12h18M12 3c2.5 2.6 3.8 5.6 3.8 9s-1.3 6.4-3.8 9c-2.5-2.6-3.8-5.6-3.8-9s1.3-6.4 3.8-9z',
  folder: 'M3 6h6l2 2h10v11H3z',
}

export function Icon({ name, className = 'h-5 w-5' }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
      strokeLinecap="round" strokeLinejoin="round" className={className} aria-hidden="true">
      <path d={ICONS[name]} />
    </svg>
  )
}

export function PageHeader({ title, subtitle, action }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="font-display text-4xl font-bold leading-tight tracking-tight text-ink">{title}</h1>
        {subtitle && <p className="mt-2 max-w-2xl text-base text-muted">{subtitle}</p>}
      </div>
      {action}
    </div>
  )
}

export function Card({ title, action, children, className = '' }) {
  return (
    <section className={`rounded-2xl border border-line bg-panel p-5 ${className}`}>
      {(title || action) && (
        <div className="mb-4 flex items-center justify-between gap-2">
          {title && <h2 className="font-semibold text-slate-800">{title}</h2>}
          {action}
        </div>
      )}
      {children}
    </section>
  )
}

export function StatTile({ label, value, hint, icon, tone = 'blue' }) {
  const tones = { blue: 'bg-blue-50 text-blue-600', green: 'bg-green-50 text-green-600',
    violet: 'bg-violet-50 text-violet-600', amber: 'bg-amber-50 text-amber-600' }
  return (
    <div className="rounded-2xl border border-line bg-panel p-5">
      <div className="flex items-center justify-between">
        <span className="text-sm text-slate-500">{label}</span>
        {icon && <span className={`rounded-lg p-2 ${tones[tone]}`}><Icon name={icon} className="h-4 w-4" /></span>}
      </div>
      <div className="mt-2 font-display text-3xl font-bold tabular-nums text-slate-900">{value}</div>
      {hint && <div className="mt-1 text-xs text-slate-500">{hint}</div>}
    </div>
  )
}

const STATUS = {
  solved: ['bg-green-100 text-green-800', 'check', 'Solved'],
  unsolved: ['bg-red-100 text-red-800', 'x', 'Unsolved'],
  error: ['bg-red-100 text-red-800', 'x', 'Error'],
  running: ['bg-blue-100 text-blue-800', 'spark', 'Running'],
}

export function StatusBadge({ status }) {
  const [cls, icon, label] = STATUS[status] ?? STATUS.running
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ${cls}`}>
      <Icon name={icon} className="h-3 w-3" />{label}
    </span>
  )
}

export function Empty({ icon = 'spark', title, children, action }) {
  return (
    <div className="flex flex-col items-center rounded-2xl border border-dashed border-slate-300 bg-white px-6 py-12 text-center">
      <span className="rounded-full bg-slate-100 p-3 text-slate-500"><Icon name={icon} className="h-6 w-6" /></span>
      <h3 className="mt-3 font-semibold text-slate-800">{title}</h3>
      {children && <p className="mt-1 max-w-sm text-sm text-slate-500">{children}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

export function Loading() {
  return <div className="animate-pulse rounded-2xl bg-slate-200/70 p-12" aria-label="Loading" />
}

export function ErrorBox({ message }) {
  return <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{message}</div>
}

export function ButtonLink({ href, children, variant = 'primary' }) {
  const styles = {
    primary: 'bg-accent-gradient glow-ring text-on-accent hover:brightness-110',
    secondary: 'border border-line bg-panel text-ink hover:bg-soft',
  }
  return (
    <a href={href} className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium ${styles[variant]}`}>
      {children}
    </a>
  )
}

export function CodeBlock({ code, name = 'code' }) {
  const [copied, setCopied] = useState(false)
  async function copy() {
    await navigator.clipboard.writeText(code)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }
  // Fixed dark colours on purpose: code reads best on dark in both themes.
  return (
    <div className="overflow-hidden rounded-xl bg-code">
      <div className="flex items-center justify-between border-b border-[#2c2925] py-1.5 pl-3.5 pr-2 text-[13px] text-[#a8a29a]">
        <span>{name}</span>
        <button onClick={copy} type="button" className="min-h-[30px] rounded-lg px-2.5 text-[#d6d1c9] hover:bg-[#2c2925]">
          {copied ? 'Copied' : 'Copy'}
        </button>
      </div>
      <pre className="max-h-[440px] overflow-auto p-3.5 font-mono text-[13px] leading-relaxed text-[#ece8e1]">{code}</pre>
    </div>
  )
}

export function JsonValue({ value }) {
  if (value === null || value === undefined) return <span className="text-sm italic text-slate-400">none</span>
  const text = typeof value === 'string' ? value : JSON.stringify(value, null, 2)
  return <pre className="max-h-72 overflow-auto whitespace-pre-wrap rounded-xl bg-soft p-3 font-mono text-[13px] text-ink">{text}</pre>
}

export function timeAgo(epochSeconds) {
  const s = Math.max(0, Date.now() / 1000 - epochSeconds)
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  return new Date(epochSeconds * 1000).toLocaleDateString()
}

export const fmtSeconds = (ms) => `${(ms / 1000).toFixed(1)} s`

// Shorten JSON for display: long logs passed as arguments would swamp a step.
export function preview(value, max = 300) {
  const text = typeof value === 'string' ? value : JSON.stringify(value)
  return text && text.length > max ? `${text.slice(0, max)}…` : text
}

// What a task meant for the library: learned a new tool, reused one, or failed.
export function outcome(t) {
  if (t.mode === 'workspace') {
    return t.status === 'solved'
      ? { key: 'sandbox', label: 'Sandbox', icon: 'terminal', cls: 'bg-soft text-ink' }
      : { key: 'failed', label: 'Sandbox · not solved', icon: 'x', cls: 'bg-red-50 text-red-700' }
  }
  if (t.status !== 'solved') return { key: 'failed', label: 'Not solved', icon: 'x', cls: 'bg-red-50 text-red-700' }
  if (t.skill_created) return { key: 'learned', label: 'Learned', tool: t.skill_created, icon: 'spark', cls: 'bg-brick-soft text-brick' }
  if (t.skills_used?.length > 1) return { key: 'reused', label: 'Chained', tool: t.skills_used.join(' + '), icon: 'bolt', cls: 'bg-ok-soft text-ok' }
  if (t.skills_used?.length) return { key: 'reused', label: 'Reused', tool: t.skills_used[0], icon: 'bolt', cls: 'bg-ok-soft text-ok' }
  return { key: 'solved', label: 'Solved', icon: 'check', cls: 'bg-ok-soft text-ok' }
}

export function OutcomeChip({ task, link = false }) {
  const o = outcome(task)
  const body = (
    <>
      <Icon name={o.icon} className="h-3.5 w-3.5" />{o.label}
      {o.tool && <span className="font-mono font-normal">{o.tool}</span>}
    </>
  )
  const cls = `inline-flex max-w-full items-center gap-1.5 truncate rounded-full px-2.5 py-1 text-xs font-semibold ${o.cls}`
  return link && o.tool && !o.tool.includes(' + ')
    ? <a href={`#/tools/live/${o.tool}`} className={`${cls} hover:underline`}>{body}</a>
    : <span className={cls}>{body}</span>
}
