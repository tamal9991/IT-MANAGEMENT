import os

from app import sandbox
from app.executor import run_skill


def test_run_python_ok_and_env_is_minimal():
    os.environ["LLM_API_KEY_PROBE"] = "secret"
    res = sandbox.run_python({"a.py": "import os; print(sorted(os.environ))"}, ["a.py"])
    assert res.ok and "LLM_API_KEY_PROBE" not in res.stdout


def test_run_tests_pass_and_fail():
    tool = "def add(a, b):\n    return a + b\n"
    good = "from tool import add\n\ndef test_add():\n    assert add(1, 2) == 3\n"
    bad = "from tool import add\n\ndef test_add():\n    assert add(1, 2) == 4\n"
    assert sandbox.run_tests(tool, good).ok
    res = sandbox.run_tests(tool, bad)
    assert not res.ok and "assert 3 == 4" in res.stdout


def test_skill_success_ignores_prints():
    code = "def f(x):\n    print('noise')\n    return {'double': x * 2}\n"
    assert run_skill(code, "f", {"x": 4}).value == {"double": 8}


def test_skill_exception():
    res = run_skill("def f():\n    raise ValueError('boom')\n", "f", {})
    assert not res.ok and "ValueError: boom" in res.error


def test_skill_timeout():
    res = run_skill("def f():\n    while True: pass\n", "f", {}, timeout=1)
    assert not res.ok and "Timed out" in res.error


def test_skill_non_json_output():
    res = run_skill("def f():\n    return {1, 2}\n", "f", {})
    assert not res.ok and "not JSON serializable" in res.error


def test_skill_bad_name():
    assert not run_skill("x=1", "os.system", {}).ok
