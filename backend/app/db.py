"""SQLite schema and queries. One short-lived connection per call keeps it thread-safe for the WS worker."""
import json
import sqlite3
import time

from app import config

DB_PATH = config.DATA_DIR / "itm.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS skills (
    id INTEGER PRIMARY KEY, library TEXT NOT NULL, name TEXT NOT NULL,
    description TEXT, signature TEXT, code TEXT, tests TEXT, created_at REAL,
    source_task_id INTEGER, times_used INTEGER DEFAULT 0, times_succeeded INTEGER DEFAULT 0,
    replaced_by TEXT, UNIQUE(library, name)
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY, run_id TEXT, mode TEXT, task TEXT, input TEXT, expected TEXT,
    status TEXT DEFAULT 'running', attempts INTEGER DEFAULT 0, llm_calls INTEGER DEFAULT 0,
    real_calls INTEGER DEFAULT 0, duration_ms INTEGER DEFAULT 0, skills_used TEXT DEFAULT '[]',
    skill_created TEXT, result TEXT, created_at REAL
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY, task_id INTEGER, type TEXT, message TEXT, data TEXT, ts REAL
);
CREATE TABLE IF NOT EXISTS bench_results (
    id INTEGER PRIMARY KEY, run_id TEXT, mode TEXT, task_key TEXT, family TEXT, task TEXT,
    solved INTEGER, attempts INTEGER, llm_calls INTEGER, real_calls INTEGER,
    duration_ms INTEGER, created_at REAL
);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def init() -> None:
    with connect() as c:
        c.executescript(SCHEMA)
        cols = {r[1] for r in c.execute("PRAGMA table_info(skills)")}
        if "replaced_by" not in cols:  # databases created before self-repair
            c.execute("ALTER TABLE skills ADD COLUMN replaced_by TEXT")


def rows(sql: str, params=()) -> list[dict]:
    with connect() as c:
        return [dict(r) for r in c.execute(sql, params).fetchall()]


def execute(sql: str, params=()) -> int:
    """Run a write; returns lastrowid."""
    with connect() as c:
        return c.execute(sql, params).lastrowid


# --- tasks & events ---------------------------------------------------------

def create_task(task: str, input_, expected, mode: str, run_id: str) -> int:
    return execute(
        "INSERT INTO tasks (run_id, mode, task, input, expected, created_at) VALUES (?,?,?,?,?,?)",
        (run_id, mode, task, json.dumps(input_), json.dumps(expected), time.time()),
    )


def finish_task(task_id: int, **fields) -> None:
    for key in ("skills_used", "result"):
        if key in fields:
            fields[key] = json.dumps(fields[key])
    cols = ", ".join(f"{k} = ?" for k in fields)  # keys come from our own code, never user input
    execute(f"UPDATE tasks SET {cols} WHERE id = ?", (*fields.values(), task_id))


def add_event(task_id: int, type_: str, message: str, data) -> None:
    execute(
        "INSERT INTO events (task_id, type, message, data, ts) VALUES (?,?,?,?,?)",
        (task_id, type_, message, json.dumps(data, default=str), time.time()),
    )


def _decode_task(r: dict) -> dict:
    """JSON columns back into Python values."""
    r["skills_used"] = json.loads(r["skills_used"] or "[]")
    for key in ("input", "expected", "result"):
        r[key] = json.loads(r[key]) if r[key] else None
    return r


def list_tasks(mode: str | tuple[str, ...] = "live", limit: int = 100) -> list[dict]:
    modes = (mode,) if isinstance(mode, str) else mode
    marks = ",".join("?" * len(modes))
    out = rows(f"SELECT * FROM tasks WHERE mode IN ({marks}) ORDER BY id DESC LIMIT ?", (*modes, limit))
    return [_decode_task(r) for r in out]


def get_task(task_id: int) -> dict | None:
    """One task with its full event timeline, or None."""
    found = rows("SELECT * FROM tasks WHERE id = ?", (task_id,))
    if not found:
        return None
    events = rows("SELECT type, message, data, ts FROM events WHERE task_id = ? ORDER BY id", (task_id,))
    return {**_decode_task(found[0]), "events": [{**e, "data": json.loads(e["data"] or "{}")} for e in events]}


def past_cases(skill: str, library: str, limit: int = 5) -> list[dict]:
    """Solved tasks (with an expected value) where `skill` on its own gave the verified answer: the input,
    the expected value and the arguments it was called with. A repaired version must still pass these."""
    found = rows(
        "SELECT e.task_id, e.type, e.data, t.input, t.expected FROM events e JOIN tasks t ON t.id = e.task_id"
        " WHERE t.status = 'solved' AND t.expected IS NOT NULL AND t.expected != 'null'"
        " AND e.type IN ('attempt_result', 'verify_pass', 'verify_fail')"
        " AND e.task_id IN (SELECT task_id FROM events WHERE type = 'attempt_result' AND data LIKE ?)"
        " ORDER BY e.task_id DESC, e.id", (f'%"skill": "{skill}"%',))
    cases, last = [], None  # last: this task's most recent attempt, if it was `skill` alone and ran fine
    for r in found:
        if r["type"] == "attempt_result":
            d = json.loads(r["data"])
            mine = d.get("library") == library and "kwargs" in d  # same library; old events lack both
            last = (r["task_id"], d) if mine and d.get("ok") and d.get("skill") == skill and not d.get("chain") else None
        elif r["type"] == "verify_fail":
            last = None
        elif last and last[0] == r["task_id"]:
            cases.append({"task_id": r["task_id"], "input": json.loads(r["input"]),
                          "expected": json.loads(r["expected"]), "kwargs": last[1].get("kwargs") or {}})
            last = None
            if len(cases) >= limit:
                break
    return cases


def list_tools(libraries: tuple[str, ...]) -> list[dict]:
    marks = ",".join("?" * len(libraries))
    return rows(f"SELECT * FROM skills WHERE library IN ({marks}) ORDER BY times_used DESC, name", libraries)


# --- benchmark --------------------------------------------------------------

def add_bench_result(run_id: str, mode: str, r: dict) -> None:
    execute(
        "INSERT INTO bench_results (run_id, mode, task_key, family, task, solved, attempts,"
        " llm_calls, real_calls, duration_ms, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (run_id, mode, r["key"], r["family"], r["task"], int(r["solved"]), r["attempts"],
         r["llm_calls"], r["real_calls"], r["duration_ms"], time.time()),
    )


def latest_bench(mode: str) -> list[dict]:
    last = rows("SELECT run_id FROM bench_results WHERE mode = ? ORDER BY id DESC LIMIT 1", (mode,))
    if not last:
        return []
    return rows("SELECT * FROM bench_results WHERE run_id = ? ORDER BY id", (last[0]["run_id"],))


init()
