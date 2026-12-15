"""Graph nodes as plain functions: (state, config) -> partial state update.

Events go out through config["configurable"]["emit"](type, message, data), so the same
node code feeds the WebSocket, the CLI printer and the events table.
"""
import ast
import json
import re
import subprocess

from app import config as settings
from app import db, llm, packages, safety, sandbox, verify
from app.agent import prompts
from app.agent.state import MAX_ATTEMPTS, MAX_WRITES, AgentState
from app.executor import run_skill
from app.library import SkillLibrary, reliability

INPUT_PLACEHOLDER = "$INPUT"
PREV_PLACEHOLDER = "$PREV"   # in a chain: the previous step's output
MAX_CHAIN = 3
CHAIN_DISTANCE = 0.85  # looser match: offered only as a step in a chain, never alone
CHAIN_EXTRAS = 2
CRITIC_ENABLED = settings.CRITIC
REGRESSION_CASES = 5    # past tasks a repaired tool must still solve
VERSION_SUFFIX = re.compile(r"_v\d+$")
ERROR_CHARS = 2000  # cap on pytest output sent back to the writer
UI_OUTPUT_CHARS = 800  # cap on pytest output sent to the browser


def _emit(config, type_: str, message: str, data: dict | None = None) -> None:
    emit = (config or {}).get("configurable", {}).get("emit")
    if emit:
        emit(type_, message, data or {})


def _counters(state: AgentState) -> dict:
    return {"attempt_no": state.get("attempt_no", 1), "write_no": state.get("write_no", 0)}


# --- search / attempt / verify ------------------------------------------------

def search_skills(state: AgentState, config=None) -> dict:
    lib = SkillLibrary(state["library"])
    _emit(config, "search", f"Searching skill library '{lib.name}'", _counters(state))
    found = lib.search(state["task"])
    # A tool built for this very task must be retried even if its description drifted from the wording.
    created = state.get("skill_created")
    if created and created not in {c["name"] for c in found} and (skill := lib.get(created)):
        found.append({**skill, "distance": None, "reliability": reliability(skill)})
    if found:  # chain partners: looser matches a chain may use as one of its steps
        have = {c["name"] for c in found}
        wider = lib.search(state["task"], k=len(found) + CHAIN_EXTRAS, max_distance=CHAIN_DISTANCE)
        found += [{**c, "chain_only": True} for c in wider if c["name"] not in have][:CHAIN_EXTRAS]
    names = [(c["name"], c["distance"], round(c["reliability"], 2)) for c in found]
    _emit(config, "skills_found", f"Found {len(found)} candidate skill(s)", {"skills": names, **_counters(state)})
    return {"candidates": found}


def _fail(reason: str, config, state, skill=None, kwargs=None, chain=None, single=False) -> dict:
    _emit(config, "attempt_result", reason, {"ok": False, "skill": skill, "kwargs": kwargs, "chain": chain or [],
                                             "library": state.get("library"), **_counters(state)})
    return {"chosen_skill": skill, "chain": [], "output": None, "fail_reason": reason,
            "repair_target": skill if skill and single else None}  # a failing chain is not one tool's fault


def _plan(choice) -> list[dict]:
    """The attempt reply as steps: [{"skill", "kwargs"}, ...]. One skill is a chain of one."""
    if not isinstance(choice, dict):
        raise ValueError("reply is not a JSON object")
    steps = choice.get("chain") if isinstance(choice.get("chain"), list) else [choice]
    if not steps or len(steps) > MAX_CHAIN:
        raise ValueError(f"a chain needs 1 to {MAX_CHAIN} steps")
    plan = []
    for st in steps:
        st = st if isinstance(st, dict) else {}
        skill, kwargs = st.get("skill"), st.get("kwargs") or {}
        if not (skill is None or isinstance(skill, str)) or not isinstance(kwargs, dict):
            raise ValueError("each step needs a skill name and a kwargs object")
        plan.append({"skill": skill, "kwargs": kwargs})
    return plan


def _fill(kwargs: dict, input_, prev) -> dict:
    """Replace the "$INPUT" and "$PREV" placeholders with real values."""
    values = {INPUT_PLACEHOLDER: input_, PREV_PLACEHOLDER: prev}
    return {k: values[v] if isinstance(v, str) and v in values else v for k, v in kwargs.items()}


def attempt(state: AgentState, config=None) -> dict:
    candidates = state.get("candidates", [])
    _emit(config, "attempt", f"Attempt {state['attempt_no']} of {MAX_ATTEMPTS}", _counters(state))
    if not candidates:  # quota rule: no candidates means no LLM call
        return _fail("No suitable skill in the library", config, state)

    reply = llm.chat(prompts.attempt_messages(state["task"], state["input"], candidates))
    try:
        choice = llm.extract_json(reply)
        plan = _plan(choice)
    except (ValueError, AttributeError) as e:
        return _fail(f"Could not read the attempt reply: {e}", config, state)
    by_name = {c["name"]: c for c in candidates}
    missing = [st["skill"] for st in plan if st["skill"] not in by_name]
    if missing:
        why = choice.get("reason", "model chose none") if missing == [None] else f"unknown skill {missing[0]}"
        return _fail(f"No suitable skill ({why})", config, state)
    if all(by_name[st["skill"]].get("chain_only") for st in plan):  # loose matches need a real match beside them
        return _fail(f"No suitable skill ({plan[0]['skill']} only fits as part of a chain)", config, state)

    ran, prev = [], None  # ran: what the UI shows, kwargs with placeholders still in place
    for st in plan:
        name = st["skill"]
        res = run_skill(by_name[name]["code"], name, _fill(st["kwargs"], state["input"], prev))
        if not res.ok:
            where = f" (step {len(ran) + 1} of {len(plan)})" if len(plan) > 1 else ""
            return _fail(f"Skill {name} failed{where}: {res.error}", config, state,
                         skill=name, kwargs=st["kwargs"], chain=ran, single=len(plan) == 1)
        ran.append({"skill": name, "kwargs": st["kwargs"], "output": res.value})
        prev = res.value
    names = [r["skill"] for r in ran]
    label = " → ".join(names)
    _emit(config, "attempt_result", f"{'Chain' if len(names) > 1 else 'Skill'} {label} returned a result",
          {"ok": True, "skill": names[-1], "kwargs": plan[-1]["kwargs"], "output": prev,
           "chain": ran if len(ran) > 1 else [], "library": state.get("library"), **_counters(state)})
    used = state.get("skills_used", []) + names
    return {"chosen_skill": names[-1], "chain": names, "output": prev, "fail_reason": "", "skills_used": used,
            "repair_target": names[0] if len(names) == 1 else None}  # a wrong chain is not one tool's fault


def verify_node(state: AgentState, config=None) -> dict:
    name, output = state.get("chosen_skill"), state.get("output")
    if state.get("fail_reason"):  # the attempt itself failed; nothing to check
        _emit(config, "verify_fail", state["fail_reason"], _counters(state))
        return {"passed": False}
    if state.get("expected") is not None:
        passed = verify.matches(output, state["expected"])
        reason = "Output matches expected" if passed else "Output does not match expected"
    else:
        passed, reason = verify.judge(state["task"], state["input"], output)
    lib = SkillLibrary(state["library"])
    chain = state.get("chain") or [name]
    # Only a check against a known answer moves a tool's score: an LLM judge can be swayed by injected input.
    # A wrong chain does not count against its steps (one bad step must not retire a correct helper).
    if state.get("expected") is not None and (passed or len(chain) == 1):
        for skill in chain:
            lib.record_use(skill, passed)
    _emit(config, "verify_pass" if passed else "verify_fail", reason, {"output": output, **_counters(state)})
    # The writer sees our wrong output, never the expected value.
    label = " → ".join(state.get("chain") or [name])
    fail = "" if passed else f"Skill {label} returned {prompts.preview(output)}, which is wrong ({reason})"
    return {"passed": passed, "fail_reason": fail}


# --- tool writing ---------------------------------------------------------------

def parse_tool_reply(text: str) -> dict:
    """Split the writer's reply into meta JSON, function code and tests. Raises ValueError."""
    blocks = re.findall(r"```(\w*)[ \t]*\n(.*?)```", text, re.S)
    meta = next((llm.extract_json(b) for lang, b in blocks if lang == "json"), None)
    py = [b.strip() for lang, b in blocks if lang in ("python", "py", "")]
    tests = next((b for b in py if "def test_" in b), None)
    code = next((b for b in py if b is not tests and "def " in b), None)
    if not meta or not code or not tests:
        raise ValueError("reply must contain a json block, a function block and a tests block")
    return {"name": str(meta.get("name", "")), "description": str(meta.get("description", "")),
            "signature": str(meta.get("signature", "")), "code": code, "tests": tests}


def check_tool(tool: dict) -> str:
    """Static checks before running anything. Returns an error message or ''."""
    if not re.fullmatch(r"[a-z][a-z0-9_]*", tool["name"]):
        return f"name {tool['name']!r} is not snake_case"
    try:
        tree = ast.parse(tool["code"])
    except SyntaxError as e:
        return f"SyntaxError: {e}"
    if not any(isinstance(n, ast.FunctionDef) and n.name == tool["name"] for n in tree.body):
        return f"no top-level function named {tool['name']}"
    _, bad = packages.imports_needed(tool["code"])
    if bad:
        return (f"import of {bad[0]}, which is neither standard library nor an allowed package "
                f"(allowed: {packages.summary()})")
    return safety.scan(tool["code"])


def _rename(tool: dict, new: str) -> dict:
    """Give a drafted tool another function name everywhere it appears (code incl. recursion, tests, signature)."""
    old = tool["name"]
    if old == new:
        return tool
    swap = lambda text: re.sub(rf"\b{re.escape(old)}\b", new, text)  # noqa: E731
    return {**tool, "name": new, "code": swap(tool["code"]), "tests": swap(tool["tests"]),
            "signature": swap(tool["signature"])}


def write_tool(state: AgentState, config=None) -> dict:
    write_no = state.get("write_no", 0) + 1
    counters = {**_counters(state), "write_no": write_no}
    repair_of = state.get("repair_of")
    lib = SkillLibrary(state["library"])
    if write_no == 1:  # a new write round: repair the tool that just failed, if there was exactly one
        target = state.get("repair_target")
        # repair only a tool with verified past answers: they are the regression suite that guards the fix
        repair_of = target if target and lib.get(target) and db.past_cases(target, state["library"], 1) else None
    if repair_of:
        _emit(config, "write_tool", f"Repairing {repair_of} (try {write_no} of {MAX_WRITES})",
              {**counters, "repair_of": repair_of})
    else:
        _emit(config, "write_tool", f"Writing a new tool (try {write_no} of {MAX_WRITES})", counters)
    prev = state.get("tool") or {}
    broken = lib.get(repair_of) if repair_of else None
    messages = prompts.write_messages(state["task"], state["input"], state.get("fail_reason", ""),
                                      prev.get("code", ""), state.get("test_error", ""),
                                      repair={"name": repair_of, "code": broken["code"]} if broken else None)
    try:
        tool = parse_tool_reply(llm.chat(messages, temperature=0.3))
    except ValueError as e:
        return {"write_no": write_no, "tool": None, "repair_of": repair_of,
                "test_error": f"Could not parse your reply: {e}"}
    # final library name now (a repair becomes the next _vN), so the tests run against the name that is saved
    base = VERSION_SUFFIX.sub("", repair_of) if repair_of else tool["name"]
    if re.fullmatch(r"[a-z][a-z0-9_]*", base):
        tool = _rename(tool, lib.unique_name(base))
    return {"write_no": write_no, "tool": tool, "test_error": "", "repair_of": repair_of}


def _pytest_errors(output: str) -> str:
    """Keep the `E` lines plus the tail of the traceback: enough for a rewrite, cheap in tokens."""
    lines = output.splitlines()
    e_lines = [ln for ln in lines if ln.startswith("E ")]
    return "\n".join(e_lines + ["--- tail ---"] + lines[-25:])[-ERROR_CHARS:]


def test_tool(state: AgentState, config=None) -> dict:
    tool, counters = state.get("tool"), _counters(state)
    error = state.get("test_error") or ("no tool" if not tool else check_tool(tool))
    output = ""
    if not error:
        needed, _ = packages.imports_needed(tool["code"] + "\n" + tool.get("tests", ""))
        try:
            new = packages.ensure(needed)
        except (packages.PackageError, sandbox.SandboxUnavailable, subprocess.TimeoutExpired) as e:
            new, error = [], f"could not install packages: {e}"
        if new:
            _emit(config, "packages", f"Installed {', '.join(new)} into the sandbox", {**counters, "packages": new})
    if not error:
        # the UI shows the drafted tool (code + tests) in the "Wrote a new tool" step
        _emit(config, "test_run", f"Running tests for {tool['name']}", {**counters, "tool": tool})
        res = sandbox.run_tests(tool["code"], tool["tests"])
        output = (res.stdout + "\n" + res.stderr).strip()
        error = "" if res.ok else _pytest_errors(output)
    if error:
        _emit(config, "test_fail", "Tests failed", {"error": error[-UI_OUTPUT_CHARS:], "tool": tool, **counters})
        return {"tests_passed": False, "test_error": error}
    _emit(config, "test_pass", f"All tests passed for {tool['name']}",
          {"output": output[-UI_OUTPUT_CHARS:], **counters})
    return {"tests_passed": True, "test_error": ""}


def _critic(state: AgentState, tool: dict) -> list[str]:
    """Issues found by the reviewer LLM; [] means approved. An unreadable review never blocks a tool."""
    if not CRITIC_ENABLED:
        return []
    reply = llm.chat(prompts.critic_messages(state["task"], state["input"], tool), temperature=0)
    try:
        data = llm.extract_json(reply)
        approve = data.get("approve") is True  # strict: a missing or "false"/"yes" value is not an approval
        issues = data.get("issues") or []
        issues = [issues] if isinstance(issues, str) else issues
        issues = [str(i)[:300] for i in issues if str(i).strip()][:5]
    except (ValueError, AttributeError):
        return ["the review could not be read, so the tool is not approved"]
    return [] if approve else (issues or ["rejected without a reason"])


def _regression(state: AgentState, tool: dict) -> dict:
    """A repaired tool must still solve the past tasks the old version solved (expected values stay hidden)."""
    target = state.get("repair_of")
    cases = db.past_cases(target, state["library"], REGRESSION_CASES) if target else []
    failed = []
    for c in cases:
        res = run_skill(tool["code"], tool["name"], _fill(c["kwargs"], c["input"], None))
        if not (res.ok and verify.matches(res.value, c["expected"])):
            got = res.error if not res.ok else prompts.preview(res.value)
            failed.append(f"Breaks past task #{c['task_id']} that {target} solved "
                          f"(input: {prompts.preview(c['input'])[:150]}); it now returns {got[:200]}")
    return {"of": target, "total": len(cases), "passed": len(cases) - len(failed), "failed": failed}


def review_tool(state: AgentState, config=None) -> dict:
    """Second opinion before saving: a critic LLM reviews the code; a repair must pass the old tasks."""
    tool, counters = state["tool"], _counters(state)
    issues = _critic(state, tool)
    regression = _regression(state, tool)
    ok = not issues and not regression["failed"]
    msg = "Approved in review" if ok else "Rejected in review"
    _emit(config, "review", msg, {"issues": issues, "regression": regression, "tool": tool["name"],
                                  "critic": CRITIC_ENABLED, **counters})
    review = {"issues": issues, "regression": regression}
    if ok:
        return {"tests_passed": True, "test_error": "", "review": review}
    feedback = "\n".join([f"Reviewer: {i}" for i in issues] + regression["failed"])
    return {"tests_passed": False, "test_error": feedback, "review": review}


def save_skill(state: AgentState, config=None) -> dict:
    lib = SkillLibrary(state["library"])
    saved = lib.add({**state["tool"], "source_task_id": state.get("task_id")})
    repaired = state.get("repair_of")
    if repaired:
        lib.replace(repaired, saved["name"])  # the old version is no longer offered
    _emit(config, "skill_saved", f"Saved skill {saved['name']}" + (f" (repaired {repaired})" if repaired else ""),
          {"skill": saved["name"], "repaired_from": repaired, **_counters(state)})
    next_attempt = state["attempt_no"] + 1
    _emit(config, "retry", f"Retrying the task (attempt {next_attempt})",
          {"attempt_no": next_attempt, "write_no": 0})
    return {"skill_created": saved["name"], "attempt_no": next_attempt, "write_no": 0, "tool": None,
            "repaired_from": repaired, "repair_of": None, "repair_target": None}


# --- finish ---------------------------------------------------------------------

def finish_solved(state: AgentState, config=None) -> dict:
    chain = state.get("chain") or [state["chosen_skill"]]
    msg = f"Solved by chaining {' → '.join(chain)}" if len(chain) > 1 else f"Solved with skill {chain[0]}"
    _emit(config, "solved", msg, {"output": state.get("output"), **_counters(state)})
    return {"status": "solved", "message": msg}


def finish_unsolved(state: AgentState, config=None) -> dict:
    msg = ("Could not build a working tool" if state.get("tests_passed") is False
           else f"Gave up after {MAX_ATTEMPTS} attempts")
    _emit(config, "unsolved", msg, _counters(state))
    return {"status": "unsolved", "message": msg}


# --- routing (used by graph.py) ----------------------------------------------------

def route_after_verify(state: AgentState) -> str:
    if state.get("passed"):
        return "finish_solved"
    return "write_tool" if state["attempt_no"] < MAX_ATTEMPTS else "finish_unsolved"


def route_after_test(state: AgentState) -> str:
    if state.get("tests_passed"):
        return "review_tool"
    return "write_tool" if state.get("write_no", 0) < MAX_WRITES else "finish_unsolved"


def route_after_review(state: AgentState) -> str:
    if state.get("tests_passed"):
        return "save_skill"
    return "write_tool" if state.get("write_no", 0) < MAX_WRITES else "finish_unsolved"


if __name__ == "__main__":
    print(json.dumps(parse_tool_reply('```json\n{"name":"f"}\n```\n```python\ndef f(): pass\n```\n'
                                      '```python\ndef test_f(): pass\n```'), indent=1))
