// Turns the agent's event stream (from the WebSocket or the events table) into the steps shown
// in the chat: one step per thing the agent did, with the details needed to expand it.

const NO_SKILL = 'No suitable skill in the library'
const TOOL_ICON = { run_shell: 'terminal', read_file: 'file', write_file: 'code', list_dir: 'folder', fetch_url: 'globe', install_package: 'save' }
const ROUTE_LABEL = { chat: 'Chat', tool: 'Tool', sandbox: 'Sandbox' }
const MAX_TITLE = 70

function toolTitle(tool, args) {
  const text = {
    run_shell: `$ ${args.cmd ?? ''}`,
    read_file: `Read ${args.path ?? ''}`,
    write_file: `Wrote ${args.path ?? ''}`,
    list_dir: `Listed ${args.path ?? '.'}`,
    fetch_url: `Fetched ${args.url ?? ''}`,
    install_package: `Installed ${[].concat(args.packages ?? []).join(', ')}`,
  }[tool] ?? `${tool}`
  const line = String(text).split('\n')[0]
  return line.length > MAX_TITLE ? `${line.slice(0, MAX_TITLE)}…` : line
}

function step(kind, e, extra = {}) {
  return { kind, tone: '', title: '', sub: '', detail: {}, start: e.ts, ...extra }
}

/** @param {{type: string, message: string, data?: object, ts?: number}[]} events */
export function buildSteps(events) {
  const steps = []
  const last = (kind) => [...steps].reverse().find((s) => s.kind === kind)

  for (const e of events) {
    const d = e.data ?? {}
    switch (e.type) {
      case 'search':
        steps.push(step('search', e, { icon: 'search', title: d.attempt_no > 1 ? 'Searched again' : 'Searched the tool library' }))
        break
      case 'skills_found': {
        const s = last('search')
        if (!s) break
        const names = (d.skills ?? []).map(([name]) => name)
        s.sub = names.length ? `Found ${names.join(', ')}` : 'No saved tool matches yet'
        s.detail = { matches: d.skills ?? [] }
        break
      }
      case 'attempt':
        steps.push(step('attempt', e, { icon: 'play', title: e.message }))
        break
      case 'attempt_result': {
        const s = last('attempt')
        if (!s) break
        if (d.ok && d.chain?.length) {
          s.sub = `Chained ${d.chain.map((c) => c.skill).join(' → ')}`
          s.detail = { chain: d.chain, output: d.output }
        } else if (d.ok) {
          s.sub = `Ran ${d.skill}`
          s.detail = { skill: d.skill, kwargs: d.kwargs, output: d.output }
        } else {
          s.tone = 'warn'
          s.icon = 'skip'
          s.sub = e.message === NO_SKILL ? 'No saved tool fits, so no LLM call was spent' : e.message
          s.detail = { skill: d.skill, kwargs: d.kwargs, error: e.message, chain: d.chain }
        }
        break
      }
      case 'verify_pass':
        steps.push(step('verify', e, { tone: 'ok', icon: 'check', title: 'Verified', sub: e.message }))
        break
      case 'verify_fail': {
        const prev = steps.at(-1)
        if (prev?.kind === 'attempt' && prev.tone === 'warn') break // same failure, already shown
        steps.push(step('verify', e, { tone: 'fail', icon: 'x', title: 'Answer was wrong', sub: e.message, detail: { output: d.output } }))
        break
      }
      case 'write_tool':
        steps.push(step('write', e, {
          tone: 'tool', icon: 'code', title: d.repair_of ? `Repaired ${d.repair_of}` : 'Wrote a new tool',
          sub: d.repair_of ? `It gave a wrong answer, so it is fixed instead of replaced · try ${d.write_no} of 3` : `Try ${d.write_no} of 3`,
          detail: { repair_of: d.repair_of },
        }))
        break
      case 'test_run': {
        const w = last('write')
        if (w && d.tool) {
          w.sub = w.detail.repair_of ? `Fixed version, saved as the next version · try ${d.write_no} of 3` : `${d.tool.name} · try ${d.write_no} of 3`
          w.detail = { ...w.detail, tool: d.tool }
        }
        steps.push(step('test', e, { icon: 'flask', title: 'Running tests in the sandbox', detail: { tests: d.tool?.tests } }))
        break
      }
      case 'test_pass': {
        const t = last('test')
        if (t) Object.assign(t, { tone: 'ok', title: 'Tests passed in the sandbox', sub: 'Docker sandbox, no network, 10 second limit', detail: { ...t.detail, output: d.output } })
        break
      }
      case 'test_fail': {
        const t = steps.at(-1)
        if (t?.kind === 'test') {
          Object.assign(t, { tone: 'fail', icon: 'x', title: 'Tests failed', sub: 'The error goes back to the writer for a rewrite', detail: { ...t.detail, error: d.error } })
        } else {
          // rejected before running (bad name, syntax error, non-stdlib import, unreadable reply)
          const w = last('write')
          if (w) Object.assign(w, { tone: 'fail', sub: 'Rejected before running', detail: { ...w.detail, tool: d.tool ?? w.detail.tool, error: d.error } })
        }
        break
      }
      case 'packages':
        steps.push(step('packages', e, { tone: 'ok', icon: 'save', title: `Installed ${d.packages.join(', ')}`,
          sub: 'Allowed package, added to the sandbox image; running code still has no internet' }))
        break
      case 'review': {
        const r = d.regression ?? {}
        const parts = [d.critic ? (d.issues?.length ? `critic found ${d.issues.length} issue${d.issues.length > 1 ? 's' : ''}` : 'critic approved') : null,
          r.total ? `${r.passed}/${r.total} past tasks of ${r.of} still pass` : null].filter(Boolean)
        const ok = e.message === 'Approved in review'
        steps.push(step('review', e, { tone: ok ? 'ok' : 'fail', icon: ok ? 'check' : 'x', title: ok ? 'Approved in review' : 'Rejected in review',
          sub: parts.join(' · ') || 'Checked', detail: { issues: d.issues ?? [], regression: r, critic: d.critic } }))
        break
      }
      case 'skill_saved':
        steps.push(step('save', e, { tone: 'ok', icon: 'save', title: 'Saved to the tool library',
          sub: d.repaired_from ? `${d.skill}, replacing ${d.repaired_from}` : d.skill, detail: { skill: d.skill } }))
        break
      case 'route':
        steps.push(step('route', e, { icon: 'spark', title: `Auto mode picked: ${ROUTE_LABEL[d.route] ?? d.route}`, sub: e.message, detail: { route: d.route, reason: e.message } }))
        break
      // --- sandbox mode ---
      case 'sandbox_started':
        steps.push(step('sandbox', e, { icon: 'folder', title: 'Started a Docker sandbox', sub: 'No network · only /work writable · 30 s per command', detail: { workspace: d.workspace } }))
        break
      case 'tool_call':
        steps.push(step('shell', e, { icon: TOOL_ICON[d.tool] ?? 'terminal', title: toolTitle(d.tool, d.args ?? {}), sub: e.message, detail: { tool: d.tool, args: d.args ?? {} } }))
        break
      case 'tool_result': {
        const s = last('shell')
        if (!s) break
        const failed = d.refused || d.timed_out || d.exit_code !== 0
        s.tone = failed ? 'fail' : 'ok'
        s.detail = { ...s.detail, result: d }
        s.end = e.ts
        if (d.refused) s.sub = e.message
        break
      }
      case 'agent_note':
        steps.push(step('note', e, { tone: 'warn', icon: 'skip', title: 'Unreadable reply, asked again', sub: e.message }))
        break
      case 'error':
        steps.push(step('error', e, { tone: 'fail', icon: 'x', title: 'Something went wrong', sub: e.message }))
        break
      default: // task_started, retry, solved, unsolved: shown in the message header instead
    }
  }

  // Each step lasts until the next one starts; the last one until the final event.
  const end = events.at(-1)?.ts
  steps.forEach((s, i) => {
    const next = s.end ?? steps[i + 1]?.start ?? end
    s.seconds = s.start && next ? Math.max(0, next - s.start) : null
  })
  return steps
}

/** One plain sentence that sums up a finished run. */
export function leadSentence(result) {
  if (!result) return ''
  const used = result.skills_used?.at(-1)
  const why = (result.message ?? '').toLowerCase() || 'see the steps'
  if (result.mode === 'chat') return result.output
  if (result.mode === 'workspace') {
    const steps = `${result.attempts} step${result.attempts === 1 ? '' : 's'}`
    if (result.status === 'solved') return `Done in the sandbox after ${steps}. Every command ran in an isolated Docker container.`
    if (result.status === 'unsolved') return `Not solved in the sandbox (${why}). Open the steps to see each command.`
    return `The run stopped with an error: ${result.message || 'unknown error'}`
  }
  if (result.status === 'solved' && result.skill_created && result.repaired_from) {
    return `Solved. My tool ${result.repaired_from} gave a wrong answer, so I repaired it as ${result.skill_created}: its tests, a code review and the old tasks it solved all passed, then I used it.`
  }
  if (result.status === 'solved' && result.skill_created) {
    return `Solved. I had no tool for this, so I wrote and tested ${result.skill_created} first, then used it.`
  }
  if (result.status === 'solved' && result.chain?.length > 1) {
    return `Solved by chaining ${result.chain.join(' → ')}, tools I already had: each one's output fed the next. No new code was needed.`
  }
  if (result.status === 'solved') return `Solved with ${used}, a tool I already had. No new code was needed.`
  if (result.status === 'unsolved') return `I couldn't solve this: ${why}. Open the steps to see what went wrong.`
  return `The run stopped with an error: ${result.message || 'unknown error'}`
}
