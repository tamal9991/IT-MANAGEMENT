"""Wires the nodes into a LangGraph StateGraph and runs one task end to end."""
import time
import uuid

from langgraph.graph import END, START, StateGraph

from app import db, llm
from app.agent import nodes
from app.agent.state import AgentState

RECURSION_LIMIT = 60  # worst case is ~33 steps (3 attempts, 2 tool rounds x 3 writes with review)


def build():
    g = StateGraph(AgentState)
    g.add_node("search_skills", nodes.search_skills)
    g.add_node("attempt", nodes.attempt)
    g.add_node("verify", nodes.verify_node)
    g.add_node("write_tool", nodes.write_tool)
    g.add_node("test_tool", nodes.test_tool)
    g.add_node("review_tool", nodes.review_tool)
    g.add_node("save_skill", nodes.save_skill)
    g.add_node("finish_solved", nodes.finish_solved)
    g.add_node("finish_unsolved", nodes.finish_unsolved)

    g.add_edge(START, "search_skills")
    g.add_edge("search_skills", "attempt")
    g.add_edge("attempt", "verify")
    # explicit targets: LangGraph can then draw (and check) every branch
    g.add_conditional_edges("verify", nodes.route_after_verify, ["finish_solved", "write_tool", "finish_unsolved"])
    g.add_edge("write_tool", "test_tool")
    g.add_conditional_edges("test_tool", nodes.route_after_test, ["review_tool", "write_tool", "finish_unsolved"])
    g.add_conditional_edges("review_tool", nodes.route_after_review, ["save_skill", "write_tool", "finish_unsolved"])
    g.add_edge("save_skill", "search_skills")
    g.add_edge("finish_solved", END)
    g.add_edge("finish_unsolved", END)
    return g.compile()


GRAPH = build()


def structure() -> dict:
    """The real graph as data (for the Home page diagram): node ids and edges, read from LangGraph."""
    g = GRAPH.get_graph()
    return {"nodes": list(g.nodes),
            "edges": [{"source": e.source, "target": e.target, "conditional": bool(e.conditional)} for e in g.edges]}


def run_task(task: str, input_=None, expected=None, library: str = "live",
             mode: str = "live", run_id: str | None = None, emit=None, note: dict | None = None) -> dict:
    """Run the agent on one task. Every event is stored in SQLite and passed to `emit`."""
    input_ = task if input_ in (None, "") else input_  # no input: the task text is the input
    run_id = run_id or uuid.uuid4().hex[:8]
    task_id = db.create_task(task, input_, expected, mode, run_id)

    def emit_all(type_, message, data):
        db.add_event(task_id, type_, message, data)
        if emit:
            emit(type_, message, data)

    start, calls = time.time(), llm.CallCount()
    emit_all("task_started", task, {"task_id": task_id, "attempt_no": 1, "write_no": 0})
    if note:  # how the auto-router picked this mode
        emit_all("route", note["reason"], note)
    initial = {"task_id": task_id, "task": task, "input": input_, "expected": expected,
               "library": library, "attempt_no": 1, "write_no": 0, "skills_used": []}
    try:
        final = GRAPH.invoke(initial, config={"configurable": {"emit": emit_all},
                                              "recursion_limit": RECURSION_LIMIT})
    except Exception as e:  # keep the server alive; the error is shown in the live log
        emit_all("error", f"{type(e).__name__}: {e}", {})
        final = {**initial, "status": "error", "message": str(e)}
    calls.stop()

    result = {
        "task_id": task_id, "status": final.get("status", "error"), "message": final.get("message", ""),
        "output": final.get("output"), "attempts": final.get("attempt_no", 1),
        "llm_calls": calls.logical, "real_calls": calls.real,
        "duration_ms": int((time.time() - start) * 1000),
        "skills_used": sorted(set(final.get("skills_used", []))), "skill_created": final.get("skill_created"),
        "chain": final.get("chain", []) if final.get("status") == "solved" else [],
        "repaired_from": final.get("repaired_from"),
    }
    db.finish_task(task_id, status=result["status"], attempts=result["attempts"],
                   llm_calls=result["llm_calls"], real_calls=result["real_calls"],
                   duration_ms=result["duration_ms"], skills_used=result["skills_used"],
                   skill_created=result["skill_created"], result=result["output"])
    return result
