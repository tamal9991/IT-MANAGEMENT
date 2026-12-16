"""FastAPI app: REST endpoints for the UI + a WebSocket that streams agent steps live."""
import asyncio
import hmac
import json
import threading
import time
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import config, db, llm, packages, sandbox, workspace
from app.agent import router
from app.agent.graph import run_task, structure
from app.agent.shell_agent import MAX_STEPS, run_workspace_task
from app.importer import import_tool
from app.library import SkillLibrary, is_retired, reliability
from pydantic import BaseModel, Field

APP_NAME = "IT Management"
LIVE = "live"
WORKSPACE = "workspace"  # sandbox-mode tasks: shown in history, kept out of the learning stats
RUN_MODES = ("auto", "tools", "sandbox")
TOOL_LIBRARIES = ("live", "bench_train")  # throwaway cold-benchmark libraries are not shown
ROLLING_WINDOW = 5
LOCAL_ORIGINS = {"http://localhost:5173", "http://127.0.0.1:5173"}
LOCAL_HOSTS = ["localhost", "127.0.0.1", "testserver"]  # testserver: FastAPI TestClient
MIN_ACCESS_CODE = 12
OPEN_PATHS = {"/api/health"}  # lets the UI see that a sleeping server is awake again
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
MAX_TASK_CHARS = 4000
MAX_INPUT_CHARS = 200_000
MAX_CONCURRENT_RUNS = 2  # each run can hold a container and spend LLM quota
_run_slots = threading.BoundedSemaphore(MAX_CONCURRENT_RUNS)


def access_lists(public_url: str, backend_host: str = "") -> tuple[set[str], list[str]]:
    """Allowed (origins, hosts): this computer, the one exact https site in PUBLIC_URL, and the backend's own host."""
    hosts = [*LOCAL_HOSTS, backend_host] if backend_host else LOCAL_HOSTS
    if not public_url:
        return LOCAL_ORIGINS, hosts
    url = urlsplit(public_url)
    if url.scheme != "https" or not url.hostname or "*" in url.hostname:
        raise ValueError("PUBLIC_URL must be one full https address, e.g. https://my-demo.vercel.app")
    return LOCAL_ORIGINS | {f"https://{url.netloc.lower()}"}, [*hosts, url.hostname]


def check_access_code(code: str, backend_host: str) -> None:
    """Refuse to start on a public host without a real access code: the app has no user accounts."""
    if (backend_host or code) and len(code) < MIN_ACCESS_CODE:
        raise ValueError(f"Set ACCESS_CODE to at least {MIN_ACCESS_CODE} characters")


def _code_ok(code: object) -> bool:
    if not config.ACCESS_CODE:
        return True
    return isinstance(code, str) and hmac.compare_digest(code.encode(), config.ACCESS_CODE.encode())


check_access_code(config.ACCESS_CODE, config.BACKEND_HOST)
ALLOWED_ORIGINS, ALLOWED_HOSTS = access_lists(config.PUBLIC_URL, config.BACKEND_HOST)

app = FastAPI(title=APP_NAME)


@app.middleware("http")
async def require_access_code(request: Request, call_next):
    # added before CORS, so it runs inside it and the browser can read the 401
    if request.url.path not in OPEN_PATHS and not _code_ok(request.headers.get("x-access-code")):
        return JSONResponse({"detail": "access code required"}, status_code=401)
    return await call_next(request)


app.add_middleware(CORSMiddleware, allow_origins=sorted(ALLOWED_ORIGINS),
                   allow_methods=["*"], allow_headers=["*"])
# DNS rebinding: a foreign domain that resolves to 127.0.0.1 still sends its own Host header
app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)


def _foreign_origin(origin: str | None) -> bool:
    """Browsers always send Origin cross-site; no Origin means curl, the CLI or a test."""
    return origin is not None and origin not in ALLOWED_ORIGINS


@app.middleware("http")
async def block_cross_site_writes(request: Request, call_next):
    # CORS does not stop "simple" POSTs (e.g. a hidden form posting to /api/reset), so refuse them here
    if request.method not in SAFE_METHODS and _foreign_origin(request.headers.get("origin")):
        return JSONResponse({"detail": "cross-site request refused"}, status_code=403)
    return await call_next(request)


@app.get("/api/health")
def health():
    return {"status": "ok", "app": APP_NAME, "model": config.LLM_MODEL,
            "base_url": config.LLM_BASE_URL, "cache": config.LLM_CACHE}


@app.get("/api/graph")
def graph():
    return structure()


@app.get("/api/sandbox")
def sandbox_status():
    domains = config.FETCH_ALLOWED_DOMAINS
    return {**sandbox.status(), "shell_timeout_s": workspace.SHELL_TIMEOUT, "max_steps": MAX_STEPS,
            "internet": "fetch_url only: GET, public sites, 2 MB",
            "allowed_packages": sorted(packages.PIP_NAMES),
            "fetch_domains": "any public site" if "*" in domains
                             else "sites named in the task" + (f", plus {', '.join(domains)}" if domains else "")}


@app.post("/api/sandbox/check")
def sandbox_check():
    return {"checks": workspace.self_check()}


@app.get("/api/skills")
def skills():
    return SkillLibrary(LIVE).all()


@app.get("/api/tools")
def tools(library: str = "all"):
    """Every saved tool (skill) with code and tests, from the live and benchmark libraries."""
    if library != "all" and library not in TOOL_LIBRARIES:
        raise HTTPException(status_code=400, detail=f"library must be all or one of {TOOL_LIBRARIES}")
    rows = db.list_tools(TOOL_LIBRARIES if library == "all" else (library,))
    return [{**t, "reliability": round(reliability(t), 2), "retired": is_retired(t)} for t in rows]


MAX_IMPORT_CHARS = 20_000


class ImportRequest(BaseModel):
    code: str = Field(min_length=1, max_length=MAX_IMPORT_CHARS)
    name: str | None = Field(default=None, max_length=100)
    description: str = Field(default="", max_length=500)


@app.post("/api/tools/import")
def import_tool_endpoint(req: ImportRequest):
    """Check a user's function, have the LLM write tests, run them; save it if they pass."""
    return import_tool(req.code, req.name or None, req.description.strip())


@app.get("/api/tasks")
def tasks(limit: int = 100):
    return db.list_tasks((LIVE, WORKSPACE), max(1, min(limit, 1000)))


@app.get("/api/tasks/{task_id}")
def task_detail(task_id: int):
    task = db.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@app.get("/api/quota")
def quota():
    """Remaining free requests today (OpenRouter only). Never returns the key."""
    q = llm.quota()
    return {"free_model_daily_requests": q.get("free_model_daily_requests"), "error": q.get("error")}


@app.get("/api/stats")
def stats():
    rows = list(reversed(db.list_tasks(LIVE, 1000)))  # oldest first
    out = []
    for i, r in enumerate(rows):
        window = rows[max(0, i - ROLLING_WINDOW + 1): i + 1]
        rate = sum(w["status"] == "solved" for w in window) / len(window)
        out.append({"index": i + 1, "status": r["status"], "attempts": r["attempts"],
                    "llm_calls": r["llm_calls"], "rolling_success": round(rate, 3)})
    return out


def _totals(rows: list[dict]) -> dict:
    n = len(rows) or 1
    return {"tasks": len(rows),
            "success_rate": round(sum(r["solved"] for r in rows) / n, 3),
            "avg_attempts": round(sum(r["attempts"] for r in rows) / n, 2),
            "avg_llm_calls": round(sum(r["llm_calls"] for r in rows) / n, 2),
            "avg_ms": round(sum(r["duration_ms"] for r in rows) / n)}


@app.get("/api/benchmark")
def benchmark():
    cold, trained = db.latest_bench("bench_cold"), db.latest_bench("bench_trained")
    return {"cold": cold, "trained": trained,
            "totals": {"cold": _totals(cold), "trained": _totals(trained)}}


@app.post("/api/reset")
def reset():
    SkillLibrary(LIVE).reset()
    return {"status": "ok"}


def _parse_request(raw: str) -> dict:
    """Validate the client message: task is required, input/expected are optional JSON."""
    msg = json.loads(raw)
    task = msg.get("task") if isinstance(msg, dict) else None
    if not isinstance(task, str) or not task.strip():
        raise ValueError("'task' must be a non-empty string")
    if len(task) > MAX_TASK_CHARS:
        raise ValueError(f"'task' is over {MAX_TASK_CHARS} characters")
    if len(json.dumps(msg.get("input"))) > MAX_INPUT_CHARS:
        raise ValueError(f"'input' is over {MAX_INPUT_CHARS} characters")
    mode = msg.get("mode", "tools")
    if mode not in RUN_MODES:
        raise ValueError(f"'mode' must be one of {', '.join(RUN_MODES)}")
    return {"task": task.strip(), "input": msg.get("input"), "expected": msg.get("expected"), "mode": mode}


def _run(req: dict, emit) -> dict:
    """Pick the mode (auto: ask the router), then run it. Chat replies are not stored as tasks."""
    start, calls = time.time(), llm.CallCount()  # this run's calls only, router included
    try:
        return _run_mode(req, emit, start, calls)
    finally:
        calls.stop()


def _run_mode(req: dict, emit, start: float, calls: llm.CallCount) -> dict:
    mode, note = req["mode"], None
    if mode == "auto":
        has_input = req["input"] not in (None, "")
        note = router.pick(req["task"], has_input, [s["name"] for s in SkillLibrary(LIVE).all()])
        if note["route"] == "chat":
            emit("route", note["reason"], note)
            return {"task_id": None, "mode": "chat", "status": "solved", "message": note["reply"],
                    "output": note["reply"], "attempts": 0, "llm_calls": calls.logical,
                    "real_calls": calls.real, "duration_ms": int((time.time() - start) * 1000),
                    "skills_used": [], "skill_created": None}
        mode = "sandbox" if note["route"] == "sandbox" else "tools"
    run = run_workspace_task if mode == "sandbox" else run_task
    result = run(req["task"], req["input"], req["expected"], emit=emit, note=note)
    # the live chat shows the router's call too; the stored task counts the agent's own calls
    return {**result, "llm_calls": calls.logical, "real_calls": calls.real,
            "duration_ms": int((time.time() - start) * 1000), "route": note["route"] if note else None}


@app.websocket("/ws/run")
async def ws_run(ws: WebSocket):
    # CORS does not cover WebSockets: without this any web page could drive the agent
    if _foreign_origin(ws.headers.get("origin")):
        await ws.close(code=1008)
        return
    await ws.accept()
    try:
        raw = await ws.receive_text()
        msg = json.loads(raw)
        if not _code_ok(msg.get("access_code") if isinstance(msg, dict) else None):
            raise ValueError("wrong or missing access code")
        req = _parse_request(raw)
    except (ValueError, json.JSONDecodeError) as e:
        await ws.send_text(json.dumps({"type": "error", "message": f"Bad request: {e}"}))
        await ws.close()
        return
    if not _run_slots.acquire(blocking=False):
        await ws.send_text(json.dumps({"type": "error", "message": "Busy: other tasks are running, try again shortly"}))
        await ws.close()
        return

    loop, queue = asyncio.get_running_loop(), asyncio.Queue()

    def emit(type_, message, data):  # called from the worker thread
        msg = {"type": type_, "message": message, "data": data, "ts": time.time()}  # ts: step durations in the UI
        loop.call_soon_threadsafe(queue.put_nowait, msg)

    def work():
        try:
            result = _run(req, emit)
        except Exception as e:  # e.g. "database is locked": still end the stream, or the UI waits forever
            result = {"task_id": None, "status": "error", "message": f"{type(e).__name__}: {e}", "output": None,
                      "attempts": 0, "llm_calls": 0, "real_calls": 0, "duration_ms": 0,
                      "skills_used": [], "skill_created": None}
        finally:
            _run_slots.release()
        loop.call_soon_threadsafe(queue.put_nowait, {"type": "done", **result})

    worker = asyncio.create_task(asyncio.to_thread(work))
    try:
        while True:
            msg = await queue.get()
            await ws.send_text(json.dumps(msg, default=str))
            if msg["type"] == "done":
                break
        await ws.close()
    except WebSocketDisconnect:
        pass  # browser left; the worker still finishes and saves the task
    await worker
