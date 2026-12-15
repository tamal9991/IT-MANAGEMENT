"""Import a function the user wrote: check it, have the LLM write tests, run them, save it.

Same rules as tools the agent writes (standard library or an allowed package, safety scan, tests must pass), so an
imported tool is reused on future tasks exactly like a learned one.
"""
import ast
import re

from app import llm, packages, sandbox
from app.agent import prompts
from app.agent.nodes import check_tool
from app.library import SkillLibrary

MAX_TEST_WRITES = 2  # one try + one rewrite; a function that still fails is not saved
OUTPUT_CHARS = 1500


def _pick_function(code: str, name: str | None) -> tuple[str | None, str]:
    """Returns (function name, error)."""
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return None, f"SyntaxError: {e}"
    funcs = [n.name for n in tree.body if isinstance(n, ast.FunctionDef)]
    if name:
        return (name, "") if name in funcs else (None, f"no function named {name} in the code")
    public = [f for f in funcs if not f.startswith("_")]
    if not public:
        return None, "no function found: paste one top-level def"
    if len(public) > 1:
        return None, f"several functions ({', '.join(public)}): say which one to import"
    return public[0], ""


def _parse_reply(text: str) -> tuple[dict, str]:
    """The LLM reply holds a json block (description, signature) and a tests block."""
    blocks = re.findall(r"```(\w*)[ \t]*\n(.*?)```", text, re.S)
    meta = next((llm.extract_json(b) for lang, b in blocks if lang == "json"), None)
    tests = next((b.strip() for lang, b in blocks if lang in ("python", "py", "") and "def test_" in b), None)
    if not meta or not tests:
        raise ValueError("reply must contain a json block and a tests block")
    return meta, tests


def import_tool(code: str, name: str | None = None, description: str = "", library: str = "live") -> dict:
    """Returns {"ok": bool, "tool": dict | None, "error": str, "output": str}."""
    func, error = _pick_function(code, name)
    if error:
        return {"ok": False, "tool": None, "error": error, "output": ""}
    error = check_tool({"name": func, "code": code})  # snake_case, stdlib or allowed packages, safety scan
    if error:
        return {"ok": False, "tool": None, "error": error, "output": ""}

    failure = ""
    for _ in range(MAX_TEST_WRITES):
        reply = llm.chat(prompts.import_messages(code, func, description, failure), temperature=0.2)
        try:
            meta, tests = _parse_reply(reply)
        except ValueError as e:
            failure = f"Could not read your reply: {e}"
            continue
        needed, _ = packages.imports_needed(code + "\n" + tests)
        try:
            packages.ensure(needed)
        except (packages.PackageError, sandbox.SandboxUnavailable) as e:
            return {"ok": False, "tool": None, "output": "", "error": f"could not install packages: {e}"}
        res = sandbox.run_tests(code, tests)
        output = (res.stdout + "\n" + res.stderr).strip()[-OUTPUT_CHARS:]
        if res.ok:
            tool = {"name": func, "code": code, "tests": tests,
                    "description": description or str(meta.get("description", "")),
                    "signature": str(meta.get("signature", func)), "source_task_id": None}
            saved = SkillLibrary(library).add(tool)
            return {"ok": True, "tool": saved, "error": "", "output": output}
        failure = f"Your tests failed:\n{output}"
    return {"ok": False, "tool": None, "output": failure,
            "error": "tests did not pass, so the function was not saved (check the output: the function may have a bug)"}
