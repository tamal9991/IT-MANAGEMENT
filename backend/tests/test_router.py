"""Auto mode routing with a FakeLLM (zero real API calls)."""
import json

import pytest
from fastapi.testclient import TestClient

from app import llm
from app.agent import router
from app.main import app


def fake(*replies):
    llm.set_fake(llm.FakeLLM(list(replies)))


@pytest.fixture(autouse=True)
def reset():
    yield
    llm.set_fake(None)


@pytest.mark.parametrize("route", ["tool", "sandbox"])
def test_pick_route(route):
    fake(json.dumps({"route": route, "reason": "because"}))
    assert router.pick("t", False, [])["route"] == route


def test_chat_needs_a_reply_and_bad_replies_use_the_hint():
    fake(json.dumps({"route": "chat", "reason": "hi", "reply": ""}), "no json here")
    assert router.pick("hi", True, [])["route"] == "tool"       # chat without reply -> hint
    assert router.pick("do it", False, [])["route"] == "sandbox"  # unreadable -> hint


def test_router_sees_input_hint_and_tool_names():
    fake(json.dumps({"route": "chat", "reason": "q", "reply": "I have 1 tool."}))
    llm_fake = llm._fake
    router.pick("what tools do you have?", False, ["count_failed_ssh_attempts"])
    prompt = llm_fake.seen[0][1]["content"]
    assert "Input attached: no" in prompt and "count_failed_ssh_attempts" in prompt


def test_ws_auto_chat_replies_without_a_task():
    fake(json.dumps({"route": "chat", "reason": "greeting", "reply": "Hello! I learn tools."}))
    with TestClient(app).websocket_connect("/ws/run") as ws:
        ws.send_json({"task": "hi", "mode": "auto"})
        first, done = ws.receive_json(), ws.receive_json()
    assert first["type"] == "route" and done["type"] == "done"
    assert done["mode"] == "chat" and done["output"] == "Hello! I learn tools." and done["task_id"] is None


def test_ws_auto_sandbox_runs_the_shell_agent():
    fake(json.dumps({"route": "sandbox", "reason": "needs to run code"}),
         json.dumps({"tool": "run_shell", "args": {"cmd": "echo 7"}}),
         json.dumps({"answer": 7}))
    with TestClient(app).websocket_connect("/ws/run") as ws:
        ws.send_json({"task": "print 7 with the shell", "mode": "auto", "expected": 7})
        msgs = []
        while not msgs or msgs[-1]["type"] != "done":
            msgs.append(ws.receive_json())
    done = msgs[-1]
    assert done["status"] == "solved" and done["route"] == "sandbox" and done["llm_calls"] == 3
    assert [m["type"] for m in msgs][:3] == ["task_started", "route", "sandbox_started"]
