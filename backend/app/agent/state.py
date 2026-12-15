"""The data that flows between LangGraph nodes. Each node returns only the keys it changes."""
from typing import Any, TypedDict

MAX_ATTEMPTS = 3  # 1 initial attempt + 2 retries
MAX_WRITES = 3    # rewrites allowed per tool


class AgentState(TypedDict, total=False):
    task_id: int
    task: str
    input: Any
    expected: Any
    library: str               # SkillLibrary name
    attempt_no: int            # starts at 1
    write_no: int              # resets to 0 after each saved tool
    candidates: list[dict]     # skills found by search
    chosen_skill: str | None    # the last skill run (the one whose output is checked)
    chain: list[str]            # every skill run in this attempt, in order (1 unless chaining)
    output: Any                # what the chosen skill returned
    passed: bool
    fail_reason: str           # why the last attempt failed (given to the tool writer)
    tool: dict | None          # draft tool: name, description, signature, code, tests
    test_error: str            # last pytest failure (given back to the tool writer)
    tests_passed: bool
    repair_target: str | None   # the single library tool the last attempt ran (repair it if it failed)
    repair_of: str | None       # this write round repairs that tool instead of writing a new one
    review: dict                # last critic + regression result
    repaired_from: str | None   # the tool the saved one replaced
    skills_used: list[str]
    skill_created: str | None
    status: str                # solved | unsolved
    message: str
