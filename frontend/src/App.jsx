import { useEffect, useState } from 'react'
import { parseField, runTask } from './api'
import Sidebar, { MobileNav } from './components/Sidebar'
import Analytics from './pages/Analytics'
import Benchmark from './pages/Benchmark'
import Chat from './pages/Chat'
import Home from './pages/Home'
import History from './pages/History'
import Settings from './pages/Settings'
import TaskDetail from './pages/TaskDetail'
import Tools from './pages/Tools'
import { go, useRoute } from './router'
import { Empty } from './ui'

const STORE_KEY = 'itm-chat'
const MAX_RUNS_KEPT = 20
const OLD_ROUTES = { dashboard: '/home', run: '/chat', skills: '/tools' } // links from earlier versions

function loadRuns() {
  try {
    // a run interrupted by a page reload can never finish, so mark it
    return JSON.parse(sessionStorage.getItem(STORE_KEY) ?? '[]').map((r) =>
      r.result || r.error ? r : { ...r, error: 'Interrupted by a page reload. See Task history for the outcome.' })
  } catch {
    return []
  }
}

// The chat lives here (not in the Chat page) so a run keeps streaming while you browse other pages.
function useChat(onFinished) {
  const [runs, setRuns] = useState(loadRuns)
  const running = runs.some((r) => !r.result && !r.error)
  useEffect(() => {
    sessionStorage.setItem(STORE_KEY, JSON.stringify(runs.slice(-MAX_RUNS_KEPT)))
  }, [runs])

  const update = (id, change) => setRuns((all) => all.map((r) => (r.id === id ? { ...r, ...change(r) } : r)))

  async function send({ task, input, expected, mode }) {
    const id = crypto.randomUUID()
    const request = { task: task.trim(), input: parseField(input), expected: parseField(expected), mode }
    setRuns((all) => [...all, { id, request, events: [], result: null, error: null }])
    try {
      const done = await runTask(request, (msg) => {
        if (msg.type !== 'done') update(id, (r) => ({ events: [...r.events, msg] }))
      })
      update(id, () => ({ result: done }))
    } catch (err) {
      update(id, () => ({ error: err.message }))
    } finally {
      onFinished()
    }
  }
  const clear = () => setRuns([])
  return { runs, running, send, clear }
}

export default function App() {
  const { page, param } = useRoute()
  const [refresh, setRefresh] = useState(0) // bumped after each run so pages reload their data
  const chat = useChat(() => setRefresh((n) => n + 1))

  useEffect(() => {
    if (OLD_ROUTES[page]) go(OLD_ROUTES[page])
  }, [page])

  function newChat() {
    if (chat.running) return
    chat.clear()
    go('/chat')
  }

  const pages = {
    home: <Home refresh={refresh} />,
    tools: <Tools refresh={refresh} selected={param} />,
    tasks: param ? <TaskDetail id={param} refresh={refresh} /> : <History refresh={refresh} />,
    analytics: <Analytics refresh={refresh} />,
    benchmark: <Benchmark refresh={refresh} />,
    settings: <Settings running={chat.running} onReset={() => setRefresh((n) => n + 1)} />,
  }

  return (
    <div className="flex h-full">
      <Sidebar page={page} running={chat.running} refresh={refresh} onNewChat={newChat} />
      <div className="flex min-w-0 flex-1 flex-col">
        <MobileNav page={page} />
        {page === 'chat' ? (
          <main className="min-h-0 flex-1"><Chat chat={chat} refresh={refresh} /></main>
        ) : (
          <main className="flex-1 overflow-y-auto">
            <div className="mx-auto max-w-[1240px] px-4 py-8 sm:px-[3vw]">
              {pages[page] ?? <Empty title="Page not found" action={<a className="text-brick" href="#/chat">Go to the chat</a>} />}
            </div>
          </main>
        )}
      </div>
    </div>
  )
}
