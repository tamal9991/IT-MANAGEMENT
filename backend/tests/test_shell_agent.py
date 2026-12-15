"""Sandbox-mode agent loop with a FakeLLM (zero real API calls) and the real Docker sandbox."""
import json

from app import db, llm
from app.agent import shell_agent


def j(obj):
    return json.dumps(obj)


def run(replies, **kw):
    fake = llm.FakeLLM(replies)
    llm.set_fake(fake)
    events = []
    try:
        result = shell_agent.run_workspace_task(emit=lambda t, m, d: events.append((t, m, d)), **kw)
    finally:
        llm.set_fake(None)
    return result, events, fake


def test_writes_runs_and_answers():
    replies = [
        j({"thought": "write it", "tool": "write_file", "args": {"path": "p.py", "content": "print(sum(range(10)))"}}),
        j({"thought": "run it", "tool": "run_shell", "args": {"cmd": "python p.py"}}),
        lambda msgs: j({"thought": "got it", "answer": int(msgs[-1]["content"].split("stdout:\n")[1].split()[0])}),
    ]
    result, events, _ = run(replies, task="sum 0..9 with a script", expected=45)
    assert result["status"] == "solved" and result["output"] == 45
    assert result["mode"] == "workspace" and result["llm_calls"] == 3 and result["real_calls"] == 0
    kinds = [e[0] for e in events]
    assert kinds.count("tool_call") == 2 and "verify_pass" in kinds and "sandbox_started" in kinds
    assert db.get_task(result["task_id"])["mode"] == "workspace"


def test_input_is_saved_and_expected_never_shown():
    replies = [
        j({"thought": "look", "tool": "read_file", "args": {"path": "input.txt"}}),
        lambda msgs: j({"answer": msgs[-1]["content"].split("stdout:\n")[1].split("\n")[0]}),
    ]
    result, _, _ = run(replies, task="echo the input", input_="hello", expected="hello")
    assert result["status"] == "solved"
    result2, _, fake2 = run([j({"answer": 1})], task="t", expected="SECRET")
    assert result2["status"] == "unsolved"
    assert all("SECRET" not in m["content"] for msgs in fake2.seen for m in msgs)


def test_bad_reply_and_refused_tool_are_fed_back():
    replies = [
        "I think I should run ls",  # not JSON
        j({"tool": "write_file", "args": {"path": "../escape", "content": "x"}}),  # refused
        lambda msgs: j({"answer": "ok" if "refused" in msgs[-1]["content"] else "no"}),
    ]
    result, events, fake = run(replies, task="t")
    assert result["output"] == "ok"
    assert "not valid" in fake.seen[1][-1]["content"]
    assert any(e[0] == "tool_result" and e[2].get("refused") for e in events)


def test_step_limit(monkeypatch):
    monkeypatch.setattr(shell_agent, "MAX_STEPS", 3)
    replies = [j({"tool": "list_dir", "args": {}})] * 3
    result, _, _ = run(replies, task="never ends")
    assert result["status"] == "unsolved" and result["attempts"] == 3


def test_tool_wins_over_null_answer():
    replies = [
        j({"thought": "run", "tool": "run_shell", "args": {"cmd": "echo 5"}, "answer": None}),
        j({"answer": 5}),
    ]
    result, events, _ = run(replies, task="t", expected=5)
    assert result["status"] == "solved" and any(e[0] == "tool_call" for e in events)


def test_long_output_keeps_the_end():
    replies = [
        j({"tool": "run_shell", "args": {"cmd": "python -c \"print('x' * 9000); print('LAST LINE')\""}}),
        lambda msgs: j({"answer": "LAST LINE" in msgs[-1]["content"]}),
    ]
    result, _, _ = run(replies, task="t", expected=True)
    assert result["status"] == "solved"


def test_last_step_is_announced(monkeypatch):
    monkeypatch.setattr(shell_agent, "MAX_STEPS", 2)
    replies = [j({"tool": "list_dir", "args": {}}),
               lambda msgs: j({"answer": shell_agent.LAST_STEP_NOTE in msgs[-1]["content"]})]
    result, _, _ = run(replies, task="t", expected=True)
    assert result["status"] == "solved"
