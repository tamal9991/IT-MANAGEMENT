"""Sandbox mode: the agent works in its own Linux folder with 4 tools (run_shell, read_file, write_file,
list_dir) until it can answer. LangGraph loop: think -> act -> think ... -> finish.

Like the tool writer, the agent never sees `expected`; it is only used to check the final answer.
"""
import json
import time
import uuid
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app import db, fetch, llm, packages, verify, workspace

MAX_STEPS = 16          # LLM calls per task; each one is a step
RECURSION_LIMIT = 80    # 2 graph nodes per step, plus margin
HISTORY_CHARS = 3000    # cap on each tool result sent back to the LLM (half stdout, half stderr)
LAST_STEP_NOTE = "This is your last step: reply with your final answer now."

SYSTEM = """You are an engineer working in an isolated Linux sandbox (Debian, Python 3.12, pytest).
Your working folder is /work (an in-memory disk, 256 MB). Commands have NO internet; pip install does not work (use install_package).
Only /work and /tmp are writable. Files in /work persist between your commands for this task.
30 second limit per command.

Tools:
- run_shell {"cmd": "..."}                      run a sh command in /work
- read_file {"path": "..."}                     print a file
- write_file {"path": "...", "content": "..."}  create or overwrite a file
- list_dir {"path": "."}                        list a folder
- fetch_url {"url": "https://...", "path": "page.html"}  download a public web page or file into /work
  (the ONLY way to get internet data; GET only, max 2 MB; only sites named in the task as full URLs)
- install_package {"packages": ["pandas"]}       install Python packages (pip does not work here); allowed:
  {packages}

Reply with ONE JSON object and nothing else:
{"thought": "<short plan>", "tool": "<tool name>", "args": {...}}
When you are done, reply:
{"thought": "<short summary>", "answer": <the final answer as JSON: number, string, list or object>}
Work efficiently: you have few steps. Read an input file once (all of it), then write code that does the
work. Check your work by running it before you answer. Never guess an output you could compute.""".replace("{packages}", packages.summary())


class ShellState(TypedDict, total=False):
    task_id: int
    workspace: str
    expected: Any
    messages: list[dict]
    step: int
    action: dict | None
    status: str
    message: str
    output: Any


def _emit(config, type_: str, message: str, data: dict | None = None) -> None:
    emit = (config or {}).get("configurable", {}).get("emit")
    if emit:
        emit(type_, message, data or {})


def _parse(reply: str) -> dict:
    """The LLM's next move: {"tool", "args"} or {"answer"}. Raises ValueError if unreadable."""
    data = llm.extract_json(reply)
    if not isinstance(data, dict):
        raise ValueError("reply must be a JSON object")
    if "answer" in data and not isinstance(data.get("tool"), str):  # models often fill every key
        return {"thought": str(data.get("thought", "")), "answer": data["answer"]}
    if not isinstance(data.get("tool"), str):
        raise ValueError('reply needs "tool" (with "args") or "answer"')
    return {"thought": str(data.get("thought", "")), "tool": data["tool"], "args": data.get("args") or {}}


def think(state: ShellState, config=None) -> dict:
    step = state["step"] + 1
    history = state["messages"]
    if step == MAX_STEPS:
        history = [*history, {"role": "user", "content": LAST_STEP_NOTE}]
    reply = llm.chat(history, temperature=0.2)
    messages = [*history, {"role": "assistant", "content": reply}]
    try:
        action = _parse(reply)
    except ValueError as e:
        _emit(config, "agent_note", f"Reply was not a valid action: {e}", {"step": step})
        note = f"Your reply was not valid: {e}. Reply with ONE JSON object as described."
        return {"step": step, "action": None, "messages": [*messages, {"role": "user", "content": note}]}
    return {"step": step, "action": action, "messages": messages}


def _tail(text: str, limit: int) -> str:
    return text if len(text) <= limit else f"[… {len(text) - limit} earlier chars cut]\n{text[-limit:]}"


def _observation(tool: str, res: dict) -> str:
    half = HISTORY_CHARS // 2  # keep the ends: tracebacks and test summaries are at the bottom
    return (f"{tool} -> exit {res['exit_code']}{' (timed out)' if res['timed_out'] else ''}\n"
            f"stdout:\n{_tail(res['stdout'], half)}\nstderr:\n{_tail(res['stderr'], half)}")


def act(state: ShellState, config=None) -> dict:
    a = state["action"]
    _emit(config, "tool_call", a["thought"] or a["tool"], {"tool": a["tool"], "args": a["args"], "step": state["step"]})
    try:
        res = workspace.call(state["workspace"], a["tool"], a["args"])
    except ValueError as e:  # ToolError, or a value the tools can't handle
        _emit(config, "tool_result", f"Refused: {e}", {"tool": a["tool"], "refused": True, "error": str(e)})
        obs = f"{a['tool']} refused: {e}"
    else:
        msg = "Timed out" if res["timed_out"] else f"exit {res['exit_code']}"
        _emit(config, "tool_result", msg, {"tool": a["tool"], **res})
        obs = _observation(a["tool"], res)
    return {"messages": [*state["messages"], {"role": "user", "content": obs}]}


def finish(state: ShellState, config=None) -> dict:
    a = state.get("action") or {}
    if "answer" not in a:
        msg = f"No answer after {MAX_STEPS} steps"
        _emit(config, "unsolved", msg, {})
        return {"status": "unsolved", "message": msg, "output": None}
    answer, expected = a["answer"], state.get("expected")
    if expected is not None and not verify.matches(answer, expected):
        _emit(config, "verify_fail", "Answer does not match the expected value", {"output": answer})
        return {"status": "unsolved", "message": "answer does not match the expected value", "output": answer}
    if expected is not None:
        _emit(config, "verify_pass", "Matches the expected value", {})
    _emit(config, "solved", a["thought"] or "Done", {"output": answer})
    return {"status": "solved", "message": a["thought"], "output": answer}


def route(state: ShellState) -> str:
    a = state.get("action")
    if a and "answer" in a:
        return "finish"
    if state["step"] >= MAX_STEPS:
        return "finish"
    return "act" if a else "think"


def build():
    g = StateGraph(ShellState)
    g.add_node("think", think)
    g.add_node("act", act)
    g.add_node("finish", finish)
    g.add_edge(START, "think")
    g.add_conditional_edges("think", route)
    g.add_edge("act", "think")
    g.add_edge("finish", END)
    return g.compile()


GRAPH = build()


def _first_message(task: str, has_input: bool) -> str:
    extra = "\nThe user's input is saved at /work/input.txt." if has_input else ""
    return f"Task: {task}{extra}"


def run_workspace_task(task: str, input_=None, expected=None, run_id: str | None = None, emit=None,
                       note: dict | None = None) -> dict:
    """Run one sandbox task. Same result shape as graph.run_task, so the API and UI treat both alike."""
    run_id = run_id or uuid.uuid4().hex[:8]
    has_input = input_ not in (None, "")
    task_id = db.create_task(task, input_ if has_input else None, expected, "workspace", run_id)

    def emit_all(type_, message, data):
        db.add_event(task_id, type_, message, data)
        if emit:
            emit(type_, message, data)

    start, calls = time.time(), llm.CallCount()
    emit_all("task_started", task, {"task_id": task_id})
    if note:  # how the auto-router picked this mode
        emit_all("route", note["reason"], note)
    final: dict = {}
    steps_seen = [0]  # for the step count if the run dies part way

    def track(type_, message, data):
        steps_seen[0] = max(steps_seen[0], data.get("step", 0))
        emit_all(type_, message, data)

    ws = None
    try:
        ws = workspace.create(allowed_sites=fetch.hosts_in(task))
        if has_input:
            text = input_ if isinstance(input_, str) else json.dumps(input_, indent=2)
            res = workspace.write_file(ws, "input.txt", text)
            if res["exit_code"] != 0:
                raise RuntimeError(f"could not save the input: {res['stderr']}")
        emit_all("sandbox_started", "Started a Docker sandbox", {"workspace": ws})
        initial = {"task_id": task_id, "workspace": ws, "expected": expected, "step": 0, "action": None,
                   "messages": [{"role": "system", "content": SYSTEM},
                                {"role": "user", "content": _first_message(task, has_input)}]}
        final = GRAPH.invoke(initial, config={"configurable": {"emit": track},
                                              "recursion_limit": RECURSION_LIMIT})
    except Exception as e:  # incl. SandboxUnavailable; keep the server alive, the error is shown in the chat
        emit_all("error", f"{type(e).__name__}: {e}", {})
        final = {"status": "error", "message": str(e), "step": steps_seen[0]}
    finally:
        if ws:
            workspace.close(ws)  # the container and its in-memory /work are gone
    calls.stop()

    result = {
        "task_id": task_id, "mode": "workspace", "status": final.get("status", "error"),
        "message": final.get("message", ""), "output": final.get("output"), "attempts": final.get("step", 0),
        "llm_calls": calls.logical, "real_calls": calls.real,
        "duration_ms": int((time.time() - start) * 1000), "skills_used": [], "skill_created": None,
    }
    db.finish_task(task_id, status=result["status"], attempts=result["attempts"], llm_calls=result["llm_calls"],
                   real_calls=result["real_calls"], duration_ms=result["duration_ms"], skills_used=[],
                   skill_created=None, result=result["output"])
    return result
