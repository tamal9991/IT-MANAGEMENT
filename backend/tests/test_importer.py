"""Import a user's own function: checked, tested by LLM-written tests in the sandbox, then saved."""
import pytest

from app import llm
from app.importer import import_tool
from app.library import SkillLibrary

CODE = '''def slugify(title: str) -> str:
    """Turn a title into a URL slug."""
    return "-".join(title.lower().split())
'''

GOOD_REPLY = '''```json
{"description": "Turn a title into a lowercase, hyphen-separated URL slug.", "signature": "slugify(title: str) -> str"}
```
```python
from tool import slugify

def test_basic():
    assert slugify("Hello World") == "hello-world"
```'''

WRONG_TESTS = GOOD_REPLY.replace('"hello-world"', '"Hello_World"')


@pytest.fixture
def lib():
    lib = SkillLibrary("test_import")
    lib.reset()
    yield lib
    lib.reset()
    llm.set_fake(None)


def test_import_saves_tested_tool(lib):
    llm.set_fake(llm.FakeLLM([GOOD_REPLY]))
    res = import_tool(CODE, library=lib.name)
    assert res["ok"] and res["tool"]["name"] == "slugify"
    saved = lib.get("slugify")
    assert saved and "def test_basic" in saved["tests"] and saved["source_task_id"] is None


def test_wrong_tests_get_one_rewrite(lib):
    f = llm.FakeLLM([WRONG_TESTS, GOOD_REPLY])
    llm.set_fake(f)
    res = import_tool(CODE, library=lib.name)
    assert res["ok"] and "Hello_World" in f.seen[1][-1]["content"]  # rewrite saw the failure


def test_gives_up_after_failed_rewrites(lib):
    llm.set_fake(llm.FakeLLM([WRONG_TESTS, WRONG_TESTS]))
    res = import_tool(CODE, library=lib.name)
    assert not res["ok"] and "tests did not pass" in res["error"] and lib.get("slugify") is None


@pytest.mark.parametrize("code,needle", [
    ("import os\ndef wipe(p):\n    os.remove(p)\n", "blocked for safety"),
    ("import requests\ndef f():\n    return 1\n", "neither standard library nor an allowed package"),
    ("def f(:\n", "SyntaxError"),
    ("x = 1\n", "no function"),
    ("def a():\n    pass\n\ndef b():\n    pass\n", "say which one"),
])
def test_bad_code_rejected_without_llm_call(lib, code, needle):
    llm.set_fake(llm.FakeLLM([]))  # any LLM call would raise
    res = import_tool(code, library=lib.name)
    assert not res["ok"] and needle in res["error"]


def test_name_picks_function_when_several(lib):
    code = CODE + "\n\ndef _helper():\n    return 1\n"
    llm.set_fake(llm.FakeLLM([GOOD_REPLY]))
    assert import_tool(code, name="slugify", library=lib.name)["ok"]
