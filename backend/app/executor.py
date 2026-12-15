"""Run one skill function with kwargs inside the sandbox and get its JSON result back."""
import json
from dataclasses import dataclass
from typing import Any

from app.sandbox import DEFAULT_TIMEOUT, run_python

RESULT_MARKER = "__ITM_RESULT__"  # skills may print; only the marked line is the result
MAX_RESULT_CHARS = 100_000  # a result is stored in SQLite and sent to the browser

RUNNER = f"""
import json
from skill import {{func}}
kwargs = json.load(open("kwargs.json"))
result = {{func}}(**kwargs)
print("{RESULT_MARKER}" + json.dumps(result))
"""


@dataclass(frozen=True)
class ExecResult:
    ok: bool
    value: Any = None
    error: str = ""


def _last_error_line(stderr: str) -> str:
    lines = [ln for ln in stderr.strip().splitlines() if ln.strip()]
    return lines[-1] if lines else "unknown error"


def run_skill(code: str, func_name: str, kwargs: dict, timeout: int = DEFAULT_TIMEOUT) -> ExecResult:
    if not func_name.isidentifier():
        return ExecResult(False, error=f"invalid function name: {func_name!r}")
    try:
        kwargs_json = json.dumps(kwargs)
    except TypeError as e:
        return ExecResult(False, error=f"kwargs not JSON-serialisable: {e}")
    files = {
        "skill.py": code,
        "kwargs.json": kwargs_json,
        "runner.py": RUNNER.format(func=func_name),
    }
    res = run_python(files, ["runner.py"], timeout)
    if res.timed_out:
        return ExecResult(False, error=res.stderr)
    if not res.ok:
        return ExecResult(False, error=_last_error_line(res.stderr))
    for line in reversed(res.stdout.splitlines()):
        if line.startswith(RESULT_MARKER):
            if len(line) > MAX_RESULT_CHARS:
                return ExecResult(False, error=f"result is over {MAX_RESULT_CHARS} characters")
            try:
                return ExecResult(True, value=json.loads(line[len(RESULT_MARKER):]))
            except json.JSONDecodeError as e:
                return ExecResult(False, error=f"bad JSON output: {e}")
    return ExecResult(False, error="skill produced no result")
