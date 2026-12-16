"""API + WebSocket with FakeLLM. Uses the live library of the throwaway test data folder."""
import json

import pytest
from fastapi.testclient import TestClient

from app import llm, main
from app.main import app
from tests.test_nodes import CRITIC_OK, GOOD_TOOL_REPLY

client = TestClient(app)


def test_health_and_reset():
    assert client.get("/api/health").json()["app"] == "IT Management"
    assert client.post("/api/reset").json() == {"status": "ok"}
    assert client.get("/api/skills").json() == []


def test_ws_streams_events_then_done():
    client.post("/api/reset")
    pick = json.dumps({"skill": "double_it", "kwargs": {"x": "$INPUT"}})
    llm.set_fake(llm.FakeLLM([GOOD_TOOL_REPLY, CRITIC_OK, pick]))
    try:
        with client.websocket_connect("/ws/run") as ws:
            ws.send_text(json.dumps({"task": "Double this number", "input": 4, "expected": 8}))
            msgs = []
            while not msgs or msgs[-1]["type"] != "done":
                msgs.append(json.loads(ws.receive_text()))
    finally:
        llm.set_fake(None)
    types = [m["type"] for m in msgs]
    assert types[0] == "task_started" and "skill_saved" in types
    assert msgs[-1]["status"] == "solved" and msgs[-1]["output"] == 8

    assert [s["name"] for s in client.get("/api/skills").json()] == ["double_it"]
    task = client.get("/api/tasks").json()[0]
    assert task["status"] == "solved" and task["input"] == 4 and task["result"] == 8
    detail = client.get(f"/api/tasks/{task['id']}").json()
    assert detail["events"][0]["type"] == "task_started" and detail["events"][-1]["type"] == "solved"
    assert client.get("/api/tasks/999999").status_code == 404
    assert client.get("/api/stats").json()[-1]["rolling_success"] > 0
    assert set(client.get("/api/benchmark").json()) == {"cold", "trained", "totals"}
    assert "double_it" in [t["name"] for t in client.get("/api/tools").json()]
    assert client.get("/api/tools?library=bench_cold").status_code == 400
    run = next(m for m in msgs if m["type"] == "test_run")
    assert run["data"]["tool"]["name"] == "double_it" and "ts" in run


def test_ws_rejects_bad_request():
    with client.websocket_connect("/ws/run") as ws:
        ws.send_text(json.dumps({"task": "  "}))
        assert json.loads(ws.receive_text())["type"] == "error"


def test_sandbox_status_is_on():
    from fastapi.testclient import TestClient
    from app.main import app
    data = TestClient(app).get("/api/sandbox").json()
    assert data["on"] is True and data["network"] == "none" and data["engine"].startswith("Docker")


def test_cross_site_requests_refused():
    import pytest
    from fastapi.testclient import TestClient
    from starlette.websockets import WebSocketDisconnect
    from app.main import app
    c = TestClient(app)
    assert c.post("/api/reset", headers={"Origin": "https://evil.example"}).status_code == 403
    assert c.get("/api/health", headers={"Host": "evil.example"}).status_code == 400  # DNS rebinding
    with pytest.raises(WebSocketDisconnect):
        with c.websocket_connect("/ws/run", headers={"Origin": "https://evil.example"}) as ws:
            ws.receive_text()


def test_ws_rejects_bad_mode_and_huge_task():
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    for msg in ({"task": "x", "mode": "root"}, {"task": "x" * 5000}):
        with c.websocket_connect("/ws/run") as ws:
            ws.send_json(msg)
            assert "Bad request" in ws.receive_json()["message"]


def test_graph_endpoint_has_every_branch():
    from fastapi.testclient import TestClient
    from app.main import app
    g = TestClient(app).get("/api/graph").json()
    edges = {(e["source"], e["target"]) for e in g["edges"]}
    assert ("verify", "write_tool") in edges and ("review_tool", "save_skill") in edges
    assert ("save_skill", "search_skills") in edges and ("test_tool", "write_tool") in edges


def test_access_lists_stay_local_unless_a_public_url_is_set():
    origins, hosts = main.access_lists("")
    assert all("localhost" in o or "127.0.0.1" in o for o in origins)
    origins, hosts = main.access_lists("https://My-Demo.trycloudflare.com/")
    assert "https://my-demo.trycloudflare.com" in origins and "my-demo.trycloudflare.com" in hosts
    assert "https://evil.example" not in origins and "*" not in hosts


@pytest.mark.parametrize("bad", ["http://demo.example.com", "demo.example.com", "https://*", "*", "https://*.example.com"])
def test_access_lists_refuse_unsafe_public_urls(bad):
    with pytest.raises(ValueError):
        main.access_lists(bad)


def test_access_lists_allow_the_render_host_but_not_as_an_origin():
    origins, hosts = main.access_lists("https://ui.vercel.app", "api.onrender.com")
    assert "api.onrender.com" in hosts and "https://api.onrender.com" not in origins


def test_public_host_needs_a_long_access_code():
    main.check_access_code("", "")  # local use: no code
    main.check_access_code("a-long-enough-code", "api.onrender.com")
    for code, host in [("", "api.onrender.com"), ("short", "api.onrender.com"), ("short", "")]:
        with pytest.raises(ValueError):
            main.check_access_code(code, host)


def test_access_code_guards_the_api_and_the_websocket(monkeypatch):
    monkeypatch.setattr(main.config, "ACCESS_CODE", "correct-horse-battery")
    origin = {"Origin": "http://localhost:5173"}
    assert client.get("/api/health").status_code == 200
    refused = client.get("/api/tasks", headers=origin)
    assert refused.status_code == 401 and refused.headers["access-control-allow-origin"] == origin["Origin"]
    assert client.post("/api/reset", headers={"X-Access-Code": "wrong"}).status_code == 401
    assert client.get("/api/tasks", headers={"X-Access-Code": "correct-horse-battery"}).status_code == 200
    preflight = client.options("/api/tasks", headers={**origin, "Access-Control-Request-Method": "GET",
                                                      "Access-Control-Request-Headers": "x-access-code"})
    assert preflight.status_code == 200
    with client.websocket_connect("/ws/run") as ws:
        ws.send_text(json.dumps({"task": "hi", "access_code": "wrong"}))
        assert "access code" in ws.receive_json()["message"]
