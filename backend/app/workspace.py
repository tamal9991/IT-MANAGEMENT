"""A per-task sandbox plus the 4 tools the shell agent may call.

Each workspace is one long-lived Docker container (sandbox.Box) whose /work is an in-memory disk, so files
persist between tool calls, nothing touches the host disk, and close() throws it all away. read/write run
inside the container too, so a symlink planted by the agent can only point inside the container.
"""
import posixpath
import subprocess
import threading

from app import fetch, packages
from app.sandbox import Box, SandboxUnavailable, current_image

SHELL_TIMEOUT = 30
FILE_TIMEOUT = 10
MAX_OUTPUT = 4000          # chars of stdout/stderr returned to the LLM and the UI
MAX_WRITE = 200_000        # chars per write_file

_boxes: dict[str, Box] = {}
_sites: dict[str, tuple[str, ...]] = {}  # per workspace: sites the user named in the task
_lock = threading.Lock()
COPY_TIMEOUT = 120


class ToolError(ValueError):
    """Bad tool call from the LLM (unknown tool, bad path, missing argument)."""


def create(allowed_sites: list[str] | tuple[str, ...] = ()) -> str:
    """A new box. `allowed_sites`: hosts fetch_url may reach for this task (those the user named)."""
    box = Box()
    with _lock:
        _boxes[box.name] = box
        _sites[box.name] = tuple(allowed_sites)
    return box.name


def close(workspace_id: str) -> None:
    with _lock:
        box = _boxes.pop(workspace_id, None)
        _sites.pop(workspace_id, None)
    if box:
        box.close()


def _box(workspace_id: str) -> Box:
    box = _boxes.get(workspace_id)
    if box is None:
        raise ToolError(f"workspace {workspace_id!r} is closed")
    return box


def safe_path(path: str) -> str:
    """Path relative to /work. Refuses anything that leaves /work."""
    if not isinstance(path, str) or not path.strip() or "\x00" in path:
        raise ToolError("path must be a non-empty string")
    p = path.strip()
    if p.startswith("/"):
        if p != "/work" and not p.startswith("/work/"):
            raise ToolError(f"path {path!r} is outside /work")
        p = p[len("/work"):].lstrip("/") or "."
    norm = posixpath.normpath(p)
    if norm == ".." or norm.startswith("../"):
        raise ToolError(f"path {path!r} is outside /work")
    return norm  # every tool passes it after "--", so a name like "-rf" is still just a file


def _cut(text: str) -> str:
    """Keep the end: tracebacks and pytest summaries are at the bottom."""
    if len(text) <= MAX_OUTPUT:
        return text
    return f"[… {len(text) - MAX_OUTPUT} earlier chars cut]\n" + text[-MAX_OUTPUT:]


def _result(res) -> dict:
    return {"exit_code": res.exit_code, "stdout": _cut(res.stdout), "stderr": _cut(res.stderr),
            "timed_out": res.timed_out}


def run_shell(workspace_id: str, cmd: str) -> dict:
    if not isinstance(cmd, str) or not cmd.strip() or "\x00" in cmd:
        raise ToolError("cmd must be a non-empty string")
    return _result(_box(workspace_id).exec(["sh", "-c", cmd], SHELL_TIMEOUT))


def read_file(workspace_id: str, path: str) -> dict:
    return _result(_box(workspace_id).exec(["cat", "--", safe_path(path)], FILE_TIMEOUT))


def write_file(workspace_id: str, path: str, content: str) -> dict:
    if not isinstance(content, str):
        raise ToolError("content must be a string")
    if len(content) > MAX_WRITE:
        raise ToolError(f"content is over {MAX_WRITE} chars")
    return _put(workspace_id, safe_path(path), content)


def _put(workspace_id: str, rel: str, data: str | bytes) -> dict:
    script = 'mkdir -p -- "$(dirname -- "$1")" && cat > "$1" && echo "wrote $(wc -c < "$1") bytes to $1"'
    return _result(_box(workspace_id).exec(["sh", "-c", script, "sh", rel], FILE_TIMEOUT, stdin=data))


def fetch_url(workspace_id: str, url: str, path: str) -> dict:
    """Download a public URL on the host side (the box has no network) and save it in /work."""
    rel = safe_path(path)
    page = fetch.fetch(url, _sites.get(workspace_id, ()))  # FetchError (a ValueError) -> "refused" for the LLM
    saved = _put(workspace_id, rel, page.body)
    if saved["exit_code"] != 0:
        return saved
    note = " (cut at 2 MB)" if page.truncated else ""
    return {**saved, "stdout": f"HTTP {page.status} {page.content_type or 'unknown type'}: saved {len(page.body)} "
                              f"bytes from {page.url} to {rel}{note}\n"}


def install_package(workspace_id: str, packages_: list) -> dict:
    """Install allowlisted packages, then move this task's /work into a box built from the new image."""
    if isinstance(packages_, str):
        packages_ = [packages_]
    if not isinstance(packages_, list) or not packages_ or len(packages_) > 5:
        raise ToolError("packages must be a list of 1 to 5 names")
    try:
        new = packages.ensure(packages_)  # PackageError (a ValueError) goes back to the LLM as "refused"
        old = _box(workspace_id)
        if old.image != current_image():  # this box predates the install (by this task or another run)
            _swap(workspace_id, old)
    except (SandboxUnavailable, subprocess.TimeoutExpired) as e:
        raise ToolError(f"install failed ({e}); use the standard library instead") from e
    names = ", ".join(packages.to_pip(packages_))
    msg = f"installed {', '.join(new)}; " if new else ""
    return {"exit_code": 0, "stdout": f"{msg}available now: {names}\n", "stderr": "", "timed_out": False}


def _swap(workspace_id: str, old: Box) -> None:
    """Move /work into a box on the current image, streamed box to box (never held in the backend's memory;
    -S keeps sparse files small; the new box's 256 MB in-memory disk caps the total)."""
    fresh = Box()
    try:
        src = subprocess.Popen(["docker", "exec", old.name, "tar", "-cSf", "-", "-C", "/work", "."],
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        dst = subprocess.run(["docker", "exec", "-i", fresh.name, "tar", "-xf", "-", "-C", "/work"],
                             stdin=src.stdout, capture_output=True, timeout=COPY_TIMEOUT)
        src.stdout.close()
        if src.wait(timeout=COPY_TIMEOUT) != 0 or dst.returncode != 0:
            raise SandboxUnavailable(f"could not copy /work: {dst.stderr.decode(errors='replace')[-200:]}")
    except BaseException:
        fresh.close()
        raise
    with _lock:
        _boxes[workspace_id] = fresh
    old.close()


def list_dir(workspace_id: str, path: str = ".") -> dict:
    return _result(_box(workspace_id).exec(["ls", "-la", "--", safe_path(path)], FILE_TIMEOUT))


TOOLS = {
    "run_shell": (run_shell, ("cmd",)),
    "read_file": (read_file, ("path",)),
    "write_file": (write_file, ("path", "content")),
    "list_dir": (list_dir, ()),
    "fetch_url": (fetch_url, ("url", "path")),
    "install_package": (install_package, ("packages",)),
}


def call(workspace_id: str, tool: str, args: dict) -> dict:
    """Validate and run one tool call from the LLM."""
    if tool not in TOOLS:
        raise ToolError(f"unknown tool {tool!r}; use one of {', '.join(TOOLS)}")
    if not isinstance(args, dict):
        raise ToolError("args must be a JSON object")
    func, required = TOOLS[tool]
    missing = [a for a in required if a not in args]
    if missing:
        raise ToolError(f"{tool} needs {', '.join(missing)}")
    allowed = set(required) | ({"path"} if tool == "list_dir" else set())
    kwargs = {k: v for k, v in args.items() if k in allowed}
    if tool == "install_package":  # `packages` would shadow the module inside the function
        kwargs = {"packages_": kwargs["packages"]}
    return func(workspace_id, **kwargs)


def self_check() -> list[dict]:
    """Run each tool once and try the walls, in a throwaway box. For the Settings page."""
    probe = "import socket; socket.create_connection(('1.1.1.1', 53), timeout=3)"
    checks = [
        ("write_file", "Write a file", lambda ws: write_file(ws, "check.txt", "hello"), lambda r: r["exit_code"] == 0),
        ("read_file", "Read it back", lambda ws: read_file(ws, "check.txt"), lambda r: r["stdout"] == "hello"),
        ("run_shell", "Run a shell command", lambda ws: run_shell(ws, "echo $((6 * 7))"), lambda r: r["stdout"].strip() == "42"),
        ("list_dir", "List the folder", lambda ws: list_dir(ws), lambda r: "check.txt" in r["stdout"]),
        ("fetch_url", "Download a web page", lambda ws: fetch_url(ws, "https://example.com", "page.html"),
         lambda r: r["exit_code"] == 0 and "HTTP 200" in r["stdout"]),
        ("no_network", "Code inside has no internet", lambda ws: run_shell(ws, f'python -c "{probe}"'),
         lambda r: "Network is unreachable" in r["stderr"]),
        ("no_system_write", "Writing outside /work is blocked", lambda ws: run_shell(ws, "touch /etc/x"),
         lambda r: "Read-only file system" in r["stderr"]),
    ]
    out = []
    ws = create(allowed_sites=["example.com"])
    try:
        for key, label, run, passed in checks:
            try:
                out.append({"key": key, "label": label, "ok": bool(passed(run(ws))), "detail": ""})
            except Exception as e:  # report each check, never crash the page
                out.append({"key": key, "label": label, "ok": False, "detail": str(e)})
    finally:
        close(ws)
    return out
