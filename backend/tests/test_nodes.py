"""Every node with FakeLLM, including the failure paths. Zero real API calls."""
import json

import pytest

from app import llm
from app.agent import nodes
from app.library import SkillLibrary

ADD_ONE = {"name": "add_one", "description": "Add one to a number.", "signature": "add_one(x: int) -> int",
           "code": "def add_one(x):\n    return x + 1\n"}

GOOD_TOOL_REPLY = """```json
{"name": "double_it", "description": "Double a number.", "signature": "double_it(x: int) -> int"}
```
```python
def double_it(x):
    \"\"\"Return x times two.\"\"\"
    return x * 2
```
```python
from tool import double_it

def test_double():
    assert double_it(3) == 6
```"""


CRITIC_OK = json.dumps({"approve": True, "issues": []})


@pytest.fixture
def lib():
    lib = SkillLibrary("test_nodes")
    lib.reset()
    yield lib
    lib.reset()


@pytest.fixture
def fake():
    def install(*replies):
        f = llm.FakeLLM(replies)
        llm.set_fake(f)
        return f
    yield install
    llm.set_fake(None)


def state(lib, **kw):
    return {"task_id": None, "task": "add one to the number", "input": 41, "expected": 42,
            "library": lib.name, "attempt_no": 1, "write_no": 0, "skills_used": [], **kw}


def collect():
    events = []
    return events, {"configurable": {"emit": lambda t, m, d: events.append(t)}}


def test_empty_library_skips_llm(lib, fake):
    fake()  # no replies: any LLM call would raise
    events, cfg = collect()
    s = state(lib)
    s.update(nodes.search_skills(s, cfg))
    s.update(nodes.attempt(s, cfg))
    assert s["candidates"] == [] and "No suitable skill" in s["fail_reason"]
    assert events == ["search", "skills_found", "attempt", "attempt_result"]


def test_attempt_and_verify_pass(lib, fake):
    lib.add(ADD_ONE)
    fake(json.dumps({"skill": "add_one", "kwargs": {"x": "$INPUT"}, "reason": "fits"}))
    s = state(lib)
    s.update(nodes.search_skills(s))
    s.update(nodes.attempt(s))
    assert s["output"] == 42
    s.update(nodes.verify_node(s))
    assert s["passed"] and nodes.route_after_verify(s) == "finish_solved"
    assert lib.get("add_one")["times_succeeded"] == 1


def test_verify_fail_hides_expected(lib, fake):
    lib.add(ADD_ONE)
    fake(json.dumps({"skill": "add_one", "kwargs": {"x": "$INPUT"}}))
    s = state(lib, expected=999)
    s.update(nodes.search_skills(s))
    s.update(nodes.attempt(s))
    s.update(nodes.verify_node(s))
    assert not s["passed"] and "999" not in s["fail_reason"]
    assert nodes.route_after_verify(s) == "write_tool"
    assert nodes.route_after_verify({**s, "attempt_no": 3}) == "finish_unsolved"


def test_llm_judge_when_no_expected(lib, fake):
    lib.add(ADD_ONE)
    fake(json.dumps({"skill": "add_one", "kwargs": {"x": 1}}), '{"correct": true, "reason": "ok"}')
    s = state(lib, expected=None)
    s.update(nodes.search_skills(s))
    s.update(nodes.attempt(s))
    s.update(nodes.verify_node(s))
    assert s["passed"]


def test_attempt_skill_crashes(lib, fake):
    lib.add({**ADD_ONE, "code": "def add_one(x):\n    raise RuntimeError('nope')\n"})
    fake(json.dumps({"skill": "add_one", "kwargs": {"x": "$INPUT"}}))
    s = state(lib)
    s.update(nodes.search_skills(s))
    s.update(nodes.attempt(s))
    assert "RuntimeError: nope" in s["fail_reason"]


def test_write_test_save_happy_path(lib, fake):
    f = fake(GOOD_TOOL_REPLY, CRITIC_OK)
    s = state(lib, fail_reason="No suitable skill")
    s.update(nodes.write_tool(s))
    s.update(nodes.test_tool(s))
    assert s["tests_passed"] and nodes.route_after_test(s) == "review_tool"
    s.update(nodes.review_tool(s))
    assert nodes.route_after_review(s) == "save_skill"
    s.update(nodes.save_skill(s))
    assert s["attempt_no"] == 2 and s["write_no"] == 0 and lib.get("double_it")
    assert "42" not in json.dumps(f.seen)  # the writer never saw `expected`


@pytest.mark.parametrize("reply,needle", [
    (GOOD_TOOL_REPLY.replace("return x * 2", "return x * 2 +"), "SyntaxError"),
    (GOOD_TOOL_REPLY.replace("== 6", "== 7"), "assert 6 == 7"),
    (GOOD_TOOL_REPLY.replace('"""Return', 'import requests\n    """Return'), "requests"),
    ("I cannot do that.", "Could not parse"),
    (GOOD_TOOL_REPLY.replace('"""Return', 'import os\n    os.system("echo hi")\n    """Return'), "blocked for safety"),
])
def test_bad_tools_fail(lib, fake, reply, needle):
    fake(reply)
    s = state(lib)
    s.update(nodes.write_tool(s))
    s.update(nodes.test_tool(s))
    assert not s["tests_passed"] and needle in s["test_error"]


def test_rewrite_gets_error_and_limit_ends_task(lib, fake):
    bad = GOOD_TOOL_REPLY.replace("== 6", "== 7")
    f = fake(bad, bad, bad)
    s = state(lib)
    for expected_route in ["write_tool", "write_tool", "finish_unsolved"]:
        s.update(nodes.write_tool(s))
        s.update(nodes.test_tool(s))
        assert nodes.route_after_test(s) == expected_route
    assert "assert 6 == 7" in f.seen[1][-1]["content"]  # rewrite prompt carried the pytest error
    assert nodes.finish_unsolved(s)["message"] == "Could not build a working tool"


# --- tool chaining ----------------------------------------------------------------

DOUBLE = {"name": "double_it", "description": "Double a number.", "signature": "double_it(x: int) -> int",
          "code": "def double_it(x):\n    return x * 2\n"}


def chain_state(lib, **kw):
    lib.add(ADD_ONE)
    lib.add(DOUBLE)
    return state(lib, candidates=[lib.get("add_one"), lib.get("double_it")], **kw)


def test_chain_passes_each_output_to_the_next(lib, fake):
    fake(json.dumps({"chain": [{"skill": "add_one", "kwargs": {"x": "$INPUT"}},
                               {"skill": "double_it", "kwargs": {"x": "$PREV"}}], "reason": "two steps"}))
    events = []
    cfg = {"configurable": {"emit": lambda t, m, d: events.append((t, m, d))}}
    s = chain_state(lib, expected=84)  # (41 + 1) * 2
    s.update(nodes.attempt(s, cfg))
    assert s["output"] == 84 and s["chain"] == ["add_one", "double_it"]
    assert s["skills_used"] == ["add_one", "double_it"]
    result = [e for e in events if e[0] == "attempt_result"][0]
    assert "add_one → double_it" in result[1] and [c["output"] for c in result[2]["chain"]] == [42, 84]
    s.update(nodes.verify_node(s))
    assert s["passed"]
    assert lib.get("add_one")["times_succeeded"] == 1 and lib.get("double_it")["times_succeeded"] == 1
    assert nodes.finish_solved(s)["message"] == "Solved by chaining add_one → double_it"


def test_chain_step_failure_names_the_step(lib, fake):
    fake(json.dumps({"chain": [{"skill": "add_one", "kwargs": {"x": "$INPUT"}},
                               {"skill": "double_it", "kwargs": {"y": "$PREV"}}]}))  # wrong argument name
    s = chain_state(lib)
    s.update(nodes.attempt(s))
    assert "double_it failed (step 2 of 2)" in s["fail_reason"] and s["output"] is None


def test_chain_rejects_unknown_skill_and_too_many_steps(lib, fake):
    step = {"skill": "add_one", "kwargs": {"x": "$INPUT"}}
    fake(json.dumps({"chain": [step, {"skill": "rm_rf", "kwargs": {}}]}), json.dumps({"chain": [step] * 4}))
    s = chain_state(lib)
    assert "unknown skill rm_rf" in nodes.attempt(s)["fail_reason"]
    assert "1 to 3 steps" in nodes.attempt(s)["fail_reason"]


def test_wrong_chain_answer_names_the_whole_chain(lib, fake):
    fake(json.dumps({"chain": [{"skill": "add_one", "kwargs": {"x": "$INPUT"}},
                               {"skill": "double_it", "kwargs": {"x": "$PREV"}}]}))
    s = chain_state(lib, expected=999)
    s.update(nodes.attempt(s))
    s.update(nodes.verify_node(s))
    assert "add_one → double_it returned 84" in s["fail_reason"] and "999" not in s["fail_reason"]
    assert lib.get("double_it")["times_used"] == 0  # a wrong chain does not blame (and retire) its steps
    assert s.get("repair_target") is None


def test_loose_match_is_offered_for_chains_only(lib, fake, monkeypatch):
    lib.add(ADD_ONE)
    lib.add(DOUBLE)
    strict, loose = lib.get("add_one"), lib.get("double_it")

    def search(self, query, k=3, max_distance=0.65):  # add_one is close, double_it only loosely
        hits = [{**strict, "distance": 0.2, "reliability": 0.5}]
        return hits + ([{**loose, "distance": 0.7, "reliability": 0.5}] if max_distance > 0.65 else [])
    monkeypatch.setattr(SkillLibrary, "search", search)
    s = state(lib, expected=84)
    s.update(nodes.search_skills(s))
    assert [(c["name"], bool(c.get("chain_only"))) for c in s["candidates"]] == [("add_one", False), ("double_it", True)]

    f = fake(json.dumps({"skill": "double_it", "kwargs": {"x": "$INPUT"}}),
             json.dumps({"chain": [{"skill": "add_one", "kwargs": {"x": "$INPUT"}},
                                   {"skill": "double_it", "kwargs": {"x": "$PREV"}}]}))
    assert "only fits as part of a chain" in nodes.attempt(s)["fail_reason"]  # never alone
    assert "double_it (only as a chain step)" in f.seen[0][1]["content"]
    assert nodes.attempt(s)["output"] == 84  # but fine inside a chain


def test_no_strict_match_means_no_chain_partners_and_no_llm_call(lib, fake):
    lib.add(DOUBLE)
    fake()  # any LLM call would raise
    s = state(lib, task="list the mounted disks over 90 percent")
    s.update(nodes.search_skills(s))
    assert s["candidates"] == [] and "No suitable skill" in nodes.attempt(s)["fail_reason"]


# --- review findings ----------------------------------------------------------------

def test_rename_covers_recursion_tests_and_signature():
    tool = {"name": "flat", "signature": "flat(d: dict) -> dict", "description": "",
            "code": "def flat(d):\n    return {k: flat(v) if isinstance(v, dict) else v for k, v in d.items()}\n",
            "tests": "from tool import flat\n\ndef test_flat():\n    assert flat({}) == {}\n"}
    out = nodes._rename(tool, "flat_v2")
    assert "flat(" not in out["code"].replace("flat_v2(", "") and "import flat_v2" in out["tests"]
    assert out["signature"].startswith("flat_v2(")


def test_failed_first_chain_step_is_not_repaired(lib, fake):
    fake(json.dumps({"chain": [{"skill": "add_one", "kwargs": {"wrong": "$INPUT"}},
                               {"skill": "double_it", "kwargs": {"x": "$PREV"}}]}))
    s = chain_state(lib)
    out = nodes.attempt(s)
    assert "step 1 of 2" in out["fail_reason"] and out["repair_target"] is None


def test_chain_of_only_loose_matches_is_refused(lib, fake):
    lib.add(ADD_ONE)
    loose = {**lib.get("add_one"), "chain_only": True}
    fake(json.dumps({"chain": [{"skill": "add_one", "kwargs": {"x": "$INPUT"}},
                               {"skill": "add_one", "kwargs": {"x": "$PREV"}}]}))
    s = state(lib, candidates=[loose])
    assert "only fits as part of a chain" in nodes.attempt(s)["fail_reason"]


@pytest.mark.parametrize("reply", [{"skill": ["a"], "kwargs": {}}, {"skill": "add_one", "kwargs": [1]},
                                   {"chain": [{"skill": {"x": 1}}]}])
def test_malformed_plan_fails_cleanly(lib, fake, reply):
    lib.add(ADD_ONE)
    fake(json.dumps(reply))
    s = state(lib, candidates=[lib.get("add_one")])
    assert "Could not read the attempt reply" in nodes.attempt(s)["fail_reason"]


def test_llm_judge_does_not_move_reliability(lib, fake):
    lib.add(ADD_ONE)
    fake(json.dumps({"skill": "add_one", "kwargs": {"x": 1}}), '{"correct": true, "reason": "ok"}')
    s = state(lib, expected=None, candidates=[lib.get("add_one")])
    s.update(nodes.attempt(s))
    s.update(nodes.verify_node(s))
    assert s["passed"] and lib.get("add_one")["times_used"] == 0


def test_replaced_tool_is_retired_and_not_offered(lib):
    lib.add(ADD_ONE)
    lib.add({**ADD_ONE, "name": "add_one_v2", "code": "def add_one_v2(x):\n    return x + 1\n"})
    lib.replace("add_one", "add_one_v2")
    assert [c["name"] for c in lib.search("add one to the number")] == ["add_one_v2"]
