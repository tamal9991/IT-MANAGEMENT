"""Static safety scan for generated or imported tools, run before any code executes.

A second line of defence, a lint rather than a wall: the Docker sandbox (no network, read-only system,
in-memory /work) is the real boundary. This refuses tools that try to run commands, open connections or
delete files, so a saved tool stays a plain function.
Note: a denylist; a determined author can get around it, which is why the sandbox exists.
"""
import ast

BLOCKED_MODULES = {
    "subprocess", "socket", "shutil", "ctypes", "multiprocessing", "importlib", "pty", "signal",
    "urllib", "http", "ftplib", "smtplib", "telnetlib", "ssl", "asyncio", "webbrowser",
}
BLOCKED_BUILTINS = {"eval", "exec", "compile", "__import__", "breakpoint", "input"}
BLOCKED_OS_CALLS = {
    "system", "popen", "remove", "unlink", "rmdir", "removedirs", "rename", "replace", "kill",
    "fork", "chmod", "chown", "truncate", "makedirs", "mkdir",
}
WRITE_MODES = set("wax+")


def _open_mode(call: ast.Call) -> str:
    if len(call.args) > 1 and isinstance(call.args[1], ast.Constant):
        return str(call.args[1].value)
    for kw in call.keywords:
        if kw.arg == "mode" and isinstance(kw.value, ast.Constant):
            return str(kw.value.value)
    return "r"


def _check_node(node: ast.AST) -> str:
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        mods = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
        for mod in mods:
            if mod.split(".")[0] in BLOCKED_MODULES:
                return f"import of {mod.split('.')[0]} (can run commands, use the network or delete files)"
    if isinstance(node, ast.Call):
        fn = node.func
        if isinstance(fn, ast.Name) and fn.id in BLOCKED_BUILTINS:
            return f"call to {fn.id}() (runs arbitrary code)"
        if isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name) and fn.value.id == "os" \
                and (fn.attr in BLOCKED_OS_CALLS or fn.attr.startswith(("exec", "spawn"))):
            return f"call to os.{fn.attr}() (changes the system)"
        if isinstance(fn, ast.Name) and fn.id == "open" and WRITE_MODES & set(_open_mode(node)):
            return "open() for writing (tools may only read files)"
    return ""


def scan(code: str) -> str:
    """Returns why the code is unsafe, or '' if it passed. Assumes the code already parses."""
    for node in ast.walk(ast.parse(code)):
        reason = _check_node(node)
        if reason:
            return f"blocked for safety: {reason}"
    return ""
