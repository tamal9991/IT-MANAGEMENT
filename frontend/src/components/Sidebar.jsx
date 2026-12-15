import { useEffect, useState } from 'react'
import { useFetch } from '../api'
import { Icon } from '../ui'

export const NAV = [
  { page: 'home', label: 'Home', icon: 'home' },
  { page: 'chat', label: 'Agent chat', icon: 'chat' },
  { page: 'tools', label: 'Tools', icon: 'wrench' },
  { page: 'tasks', label: 'Tasks', icon: 'history' },
  { page: 'analytics', label: 'Analytics', icon: 'chart' },
  { page: 'benchmark', label: 'Benchmark', icon: 'trophy' },
  { page: 'settings', label: 'Settings', icon: 'settings' },
]

const ITEM = 'flex min-h-10 items-center gap-2.5 rounded-[10px] px-2.5 text-[15px]'
const RECENT_LIMIT = 8
const HEALTH_POLL_MS = 10000 // re-check, so a backend restart shows up without a page reload

function Recent({ refresh }) {
  const { data } = useFetch(`/api/tasks?limit=${RECENT_LIMIT}`, refresh)
  if (!data?.length) return <div className="flex-1" />
  return (
    <>
      <h2 className="mx-2.5 -mb-3 mt-1.5 text-[13px] font-medium text-faint">Recent</h2>
      <div className="flex flex-1 flex-col overflow-y-auto">
        {data.map((t) => (
          <a key={t.id} href={`#/tasks/${t.id}`} title={t.task}
            className="flex min-h-9 items-center gap-2.5 rounded-[10px] px-2.5 text-sm text-muted hover:bg-ink/5 hover:text-ink">
            <span className={`h-[7px] w-[7px] shrink-0 rounded-full ${t.status === 'solved' ? 'bg-ok' : 'bg-red-600'}`} />
            <span className="truncate">{t.task}</span>
          </a>
        ))}
      </div>
    </>
  )
}

function BackendStatus() {
  const [tick, setTick] = useState(0)
  useEffect(() => {
    const id = setInterval(() => setTick((n) => n + 1), HEALTH_POLL_MS)
    return () => clearInterval(id)
  }, [])
  const { data, error } = useFetch('/api/health', tick)
  const ok = data?.status === 'ok'
  return (
    <div className="flex items-center gap-2 px-2.5 text-[13px] text-muted" title={data?.model}>
      <span className={`h-[7px] w-[7px] rounded-full ${ok ? 'bg-ok' : error ? 'bg-red-600' : 'bg-faint'}`} />
      {ok ? 'Backend online' : error ? 'Backend offline' : 'Connecting…'}
    </div>
  )
}

export default function Sidebar({ page, running, refresh, onNewChat }) {
  return (
    <aside className="sticky top-0 hidden h-screen w-[264px] shrink-0 flex-col gap-[18px] border-r border-line bg-stone px-3.5 py-[18px] md:flex">
      <a href="#/home" className="flex items-center gap-2.5 px-1.5 text-ink no-underline">
        <span className="bg-accent-gradient glow-ring grid h-9 w-9 place-items-center rounded-[11px] text-on-accent"><Icon name="bolt" className="h-[18px] w-[18px]" /></span>
        <span>
          <b className="block font-display text-[17px] font-bold leading-tight">IT Management</b>
          <small className="text-[13px] text-muted">Self-improving agent</small>
        </span>
      </a>
      <button type="button" onClick={onNewChat} disabled={running}
        className="bg-accent-gradient glow-ring flex h-11 items-center justify-center gap-2 rounded-xl text-[15px] font-semibold text-on-accent transition hover:brightness-110 disabled:opacity-50">
        <Icon name="plus" className="h-4 w-4" />New chat
      </button>
      <nav className="flex flex-col gap-0.5">
        {NAV.map((n) => (
          <a key={n.page} href={`#/${n.page}`}
            className={`${ITEM} ${page === n.page ? 'bg-brick-soft font-semibold text-ink shadow-[inset_3px_0_0_var(--color-brick)]' : 'text-muted hover:bg-ink/5 hover:text-ink'}`}>
            <Icon name={n.icon} className="h-[18px] w-[18px]" />{n.label}
            {n.page === 'chat' && running && <span className="ml-auto h-2 w-2 animate-pulse rounded-full bg-brick" />}
          </a>
        ))}
      </nav>
      <Recent refresh={refresh} />
      <BackendStatus />
    </aside>
  )
}

export function MobileNav({ page }) {
  return (
    <nav className="sticky top-0 z-10 flex gap-1 overflow-x-auto bg-stone p-2 md:hidden">
      {NAV.map((n) => (
        <a key={n.page} href={`#/${n.page}`}
          className={`flex min-h-10 shrink-0 items-center gap-1.5 rounded-[10px] px-3 text-sm ${page === n.page ? 'bg-panel font-semibold text-ink' : 'text-muted'}`}>
          <Icon name={n.icon} className="h-4 w-4" />{n.label}
        </a>
      ))}
    </nav>
  )
}
