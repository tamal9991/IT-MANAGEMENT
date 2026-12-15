"""Third-party packages for tools and the sandbox: a fixed allowlist, installed on demand.

Installing means building a Docker image layer (`pip install` runs at build time, the only moment the
network is used); code that runs in the image still has no network. The allowlist keeps typo-squatted or
malicious packages out: a tool may import only these, the sandbox agent may install only these.
"""
import ast
import json
import os
import sys
import threading

from app import sandbox

# import name -> pip name. No network clients: running code has no internet anyway.
ALLOWED = {
    "yaml": "pyyaml", "bs4": "beautifulsoup4", "lxml": "lxml", "pandas": "pandas", "numpy": "numpy",
    "dateutil": "python-dateutil", "tabulate": "tabulate", "xmltodict": "xmltodict", "jinja2": "jinja2",
    "chardet": "chardet", "packaging": "packaging", "openpyxl": "openpyxl", "markdown": "markdown",
    "jsonschema": "jsonschema", "pydantic": "pydantic",
}
PIP_NAMES = set(ALLOWED.values())
_lock = threading.Lock()  # one image build at a time


class PackageError(ValueError):
    """A package that is not on the allowlist, or a failed install."""


def summary() -> str:
    """For prompts: 'yaml (pyyaml), bs4 (beautifulsoup4), ...'."""
    return ", ".join(mod if mod == pip else f"{mod} ({pip})" for mod, pip in ALLOWED.items())


def imports_needed(code: str) -> tuple[list[str], list[str]]:
    """(pip packages the code needs from the allowlist, imports that are neither stdlib nor allowed)."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return [], []
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            mods.add(node.module.split(".")[0])
    extra = sorted(m for m in mods if m not in sys.stdlib_module_names and m != "tool")
    return sorted({ALLOWED[m] for m in extra if m in ALLOWED}), [m for m in extra if m not in ALLOWED]


def to_pip(names: list[str]) -> list[str]:
    """Accept import or pip names; refuse anything off the allowlist."""
    out = []
    for n in names:
        n = str(n).strip().lower()
        pip = ALLOWED.get(n, n)
        if pip not in PIP_NAMES:
            raise PackageError(f"{n!r} is not on the allowed package list: {summary()}")
        out.append(pip)
    return sorted(set(out))


def ensure(pip_names: list[str]) -> list[str]:
    """Make sure the sandbox image has these packages. Returns the ones newly installed."""
    wanted = to_pip(pip_names)
    if set(wanted) <= set(sandbox.installed_packages()):  # nothing to do: don't wait behind another build
        return []
    with _lock:
        have = set(sandbox.installed_packages())
        new = sorted(set(wanted) - have)
        if new:
            union = sorted(have | set(new))
            sandbox.ensure_image()  # the base image must exist before a layer goes on top
            sandbox.build_with_packages(union)  # builds the base image first if needed
            tmp = sandbox.PACKAGES_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps(union))
            os.replace(tmp, sandbox.PACKAGES_FILE)  # atomic: readers never see half a file
        return new
