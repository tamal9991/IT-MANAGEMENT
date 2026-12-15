import { useEffect, useRef, useState } from 'react'
import { useFetch } from '../api'
import Composer from '../chat/Composer'
import { AgentMessage, UserMessage } from '../chat/Messages'
import { AUTO_EXAMPLES } from '../examples'
import { Icon } from '../ui'

const CARD_ICONS = ['chat', 'wrench', 'globe']

function Welcome({ onPick }) {
  return (
    <section className="pt-[8vh]">
      <h2 className="m-0 mb-3 text-[clamp(32px,5vw,46px)] font-bold leading-[1.05] tracking-tight">What should the agent work on?</h2>
      <p className="m-0 max-w-[34em] text-[17px] text-muted">
        Ask a question or give it an IT or security job. It picks how to handle it: a direct answer, a tested tool it learns and reuses, or a Docker sandbox where it can run code and fetch web pages.
      </p>
      <div className="mt-7 grid grid-cols-[repeat(auto-fit,minmax(200px,1fr))] gap-3">
        {AUTO_EXAMPLES.map((ex, i) => (
          <button key={ex.label} type="button" onClick={() => onPick(ex)}
            className="flex min-h-[132px] flex-col gap-1.5 rounded-2xl border border-line bg-panel p-4 text-left hover:border-ink">
            <Icon name={CARD_ICONS[i]} className="h-5 w-5 text-brick" />
            <b className="mt-auto font-semibold">{ex.label}</b>
            <span className="text-sm text-muted">{ex.blurb}</span>
          </button>
        ))}
      </div>
    </section>
  )
}

export default function Chat({ chat, refresh }) {
  const { runs, running, send } = chat
  const tools = useFetch('/api/tools?library=live', refresh)
  const [picked, setPicked] = useState(null)
  const scroller = useRef(null)
  const eventCount = runs.reduce((n, r) => n + r.events.length, 0)

  // follow the newest step while the agent works
  useEffect(() => {
    scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: 'smooth' })
  }, [runs.length, eventCount])

  return (
    <div className="flex h-full flex-col">
      <header className="flex items-center gap-3 border-b border-line px-4 py-3.5 sm:px-[4vw]">
        <h1 className="m-0 text-[17px] font-semibold">Agent chat</h1>
        <span className="text-sm text-faint">live library · {tools.data ? `${tools.data.length} tools` : '…'}</span>
      </header>
      <div ref={scroller} className="flex-1 overflow-y-auto">
        <div className="mx-auto flex max-w-[780px] flex-col gap-9 px-4 pb-6 pt-8 sm:px-[3vw]">
          {runs.length === 0 && <Welcome onPick={(example) => setPicked((prev) => ({ example, n: (prev?.n ?? 0) + 1 }))} />}
          {runs.map((run) => (
            <div key={run.id} className="flex flex-col gap-9">
              <UserMessage request={run.request} />
              <AgentMessage run={run} />
            </div>
          ))}
        </div>
      </div>
      <Composer key={picked?.n ?? 0} running={running} onSend={send} initial={picked?.example} />
    </div>
  )
}
