"""Full graph runs with FakeLLM: learn a tool, then reuse it with no tool writing."""
import json

import pytest

from app import db, llm
from app.agent.graph import run_task
from app.library import SkillLibrary
from tests.test_nodes import CRITIC_OK, GOOD_TOOL_REPLY


@pytest.fixture
def lib():
    lib = SkillLibrary("test_graph")
    lib.reset()
    yield lib
    lib.reset()
    llm.set_fake(None)


def pick(name):
    return json.dumps({"skill": name, "kwargs": {"x": "$INPUT"}, "reason": "fits"})


def test_learn_then_reuse(lib):
    events = []
    llm.set_fake(llm.FakeLLM([GOOD_TOOL_REPLY, CRITIC_OK, pick("double_it")]))  # attempt 1 skips the LLM
    r1 = run_task("Double this number", 21, 42, library=lib.name, emit=lambda t, m, d: events.append(t))
    assert r1["status"] == "solved" and r1["attempts"] == 2 and r1["skill_created"] == "double_it"
    assert r1["llm_calls"] == 3 and r1["real_calls"] == 0 and "review" in events
    assert events[0] == "task_started" and "skill_saved" in events and events[-1] == "solved"

    llm.set_fake(llm.FakeLLM([pick("double_it")]))
    r2 = run_task("Multiply the value by two", 5, 10, library=lib.name)
    assert r2["status"] == "solved" and r2["attempts"] == 1 and r2["skill_created"] is None

    row = db.rows("SELECT * FROM tasks WHERE id = ?", (r2["task_id"],))[0]
    assert row["status"] == "solved" and json.loads(row["skills_used"]) == ["double_it"]
    assert lib.get("double_it")["times_succeeded"] == 2


def test_gives_up_after_three_attempts(lib):
    # Tool saves fine but always returns the wrong answer: 3 attempts, 2 tools written.
    llm.set_fake(llm.FakeLLM([GOOD_TOOL_REPLY, CRITIC_OK, pick("double_it"), GOOD_TOOL_REPLY, CRITIC_OK,
                              lambda m: pick("double_it_v2")]))
    r = run_task("Add one", 3, 4, library=lib.name)
    assert r["status"] == "unsolved" and r["attempts"] == 3
    assert {s["name"] for s in lib.all()} == {"double_it", "double_it_v2"}


def test_crash_becomes_error_event(lib):
    llm.set_fake(llm.FakeLLM([]))  # out of replies -> AssertionError inside write_tool
    events = []
    r = run_task("anything", 1, 1, library=lib.name, emit=lambda t, m, d: events.append(t))
    assert r["status"] == "error" and events[-1] == "error"


# --- self-repair, critic, regression ------------------------------------------------

BUGGY_DOUBLE = {"name": "double_it", "description": "Double a number.", "signature": "double_it(x: int) -> int",
                "code": "def double_it(x):\n    return x * 3  # bug\n", "tests": ""}


def test_wrong_tool_is_repaired_as_next_version(lib):
    lib.add(BUGGY_DOUBLE)
    fake = llm.FakeLLM([pick("double_it"), GOOD_TOOL_REPLY, CRITIC_OK, lambda m: pick("double_it_v2")])
    llm.set_fake(fake)
    events = []
    r = run_task("Double this number", 5, 10, library=lib.name, emit=lambda t, m, d: events.append((t, m, d)))
    assert r["status"] == "solved" and r["skill_created"] == "double_it_v2" and r["repaired_from"] == "double_it"
    write_prompt = fake.seen[1][1]["content"]
    assert "REPAIR" in write_prompt and "return x * 3" in write_prompt and "10" not in write_prompt
    assert any(t == "write_tool" and d.get("repair_of") == "double_it" for t, m, d in events)
    assert "def double_it_v2(" in lib.get("double_it_v2")["code"]


def test_critic_rejection_sends_feedback_to_the_writer(lib):
    reject = json.dumps({"approve": False, "issues": ["hard-codes the sample value 21"]})
    fake = llm.FakeLLM([GOOD_TOOL_REPLY, reject, GOOD_TOOL_REPLY, CRITIC_OK, pick("double_it")])
    llm.set_fake(fake)
    events = []
    r = run_task("Double this number", 21, 42, library=lib.name, emit=lambda t, m, d: events.append((t, m)))
    assert r["status"] == "solved"
    assert "Reviewer: hard-codes the sample value 21" in fake.seen[2][1]["content"]  # the rewrite prompt
    assert [m for t, m in events if t == "review"] == ["Rejected in review", "Approved in review"]
    assert "42" not in fake.seen[1][1]["content"]  # the critic never sees the expected answer


def test_unreadable_or_vague_review_does_not_approve(lib):
    # prose (could be injected) and a string "false" are not approvals; the writer tries again
    llm.set_fake(llm.FakeLLM([GOOD_TOOL_REPLY, "looks fine to me", GOOD_TOOL_REPLY, '{"approve": "false"}',
                              GOOD_TOOL_REPLY, CRITIC_OK, pick("double_it")]))
    events = []
    r = run_task("Double this number", 21, 42, library=lib.name, emit=lambda t, m, d: events.append((t, m)))
    assert r["status"] == "solved"
    assert [m for t, m in events if t == "review"] == ["Rejected in review"] * 2 + ["Approved in review"]


def test_repair_must_pass_the_old_tasks(lib):
    from app.agent import nodes
    lib.add({"name": "triple_it", "description": "Triple a number.", "signature": "triple_it(x: int) -> int",
             "code": "def triple_it(x):\n    return x * 3\n", "tests": ""})
    llm.set_fake(llm.FakeLLM([pick("triple_it")]))
    past = run_task("Triple this number", 7, 21, library=lib.name)
    assert past["status"] == "solved"

    llm.set_fake(llm.FakeLLM([CRITIC_OK, CRITIC_OK]))
    base = {"task": "Triple this number", "input": 2, "library": lib.name, "attempt_no": 2, "repair_of": "triple_it"}
    broken = {"name": "triple_it", "description": "", "signature": "", "tests": "",
              "code": "def triple_it(x):\n    return x * 3 + 1\n"}
    out = nodes.review_tool({**base, "tool": broken})
    assert not out["tests_passed"] and "Breaks past task" in out["test_error"] and "returns 22" in out["test_error"]
    assert "21" not in out["test_error"].split("returns")[0]  # the old expected answer is not revealed
    fixed = {**broken, "code": "def triple_it(x):\n    return x * 3\n"}
    out = nodes.review_tool({**base, "tool": fixed})
    assert out["tests_passed"] and out["review"]["regression"]["passed"] >= 1


def test_past_cases_come_from_the_same_library_only(lib):
    from app import db
    lib.add({"name": "square_it", "description": "Square a number.", "signature": "square_it(x: int) -> int",
             "code": "def square_it(x):\n    return x * x\n", "tests": ""})
    llm.set_fake(llm.FakeLLM([pick("square_it")]))
    assert run_task("Square this number", 3, 9, library=lib.name)["status"] == "solved"
    assert len(db.past_cases("square_it", lib.name)) == 1
    assert db.past_cases("square_it", "some_other_library") == []


def test_no_verified_history_means_new_tool_not_repair(lib):
    lib.add({**BUGGY_DOUBLE, "name": "halve_it", "code": "def halve_it(x):\n    return x * 3\n"})
    llm.set_fake(llm.FakeLLM([pick("halve_it"), GOOD_TOOL_REPLY, CRITIC_OK, pick("double_it")]))
    events = []
    r = run_task("Halve then double: just double it", 5, 10, library=lib.name,
                 emit=lambda t, m, d: events.append((t, d)))
    assert r["repaired_from"] is None  # no past verified answers to guard a repair, so write a fresh tool
    assert not any(t == "write_tool" and d.get("repair_of") for t, d in events)
