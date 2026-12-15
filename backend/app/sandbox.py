"""All code execution goes through Docker: one sandbox, same on macOS, Windows and Linux.

No host folder is ever mounted. /work is an in-memory disk (256 MB cap) inside the container, and files go
in through stdin, so nothing the code does can touch or fill the host disk. Also: no network, read-only
system, memory/CPU/process limits, not root, no host environment variables (so no API keys), and output
kept in memory is capped.

Two shapes:
- run_python():  one fresh container per call (generated tools and their pytest tests).
- Box:           one container per sandbox-mode task, kept alive between tool calls (docker exec).
"""
import hashlib
import io
import json
import os
import re
import subprocess
import tarfile
import threading
import uuid
from dataclasses import dataclass

from app import config

DEFAULT_TIMEOUT = 10
IMAGE = "itm-sandbox:1"
DOCKERFILE_DIR = config.BACKEND_DIR / "sandbox"
WORK_SIZE = "256m"
MAX_CAPTURE = 1_000_000      # bytes kept per stream; the rest is read and dropped
BOX_LIFETIME = 900           # a box kills itself after 15 min even if the backend dies
KILL_GRACE = 1               # seconds between TERM and KILL inside the container
HOST_BACKSTOP = 15           # extra seconds before the host gives up on the docker CLI
TIMED_OUT = 124              # exit code of coreutils `timeout`
DOCKER_FAILED = 125          # docker itself failed, not the user's command
LABEL = "itm-sandbox"

PACKAGES_FILE = config.DATA_DIR / "packages.json"
PACKAGE_NAME = re.compile(r"[a-z0-9][a-z0-9._-]{0,60}")
_ready_images: set[str] = set()


class SandboxUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class RunResult:
    ok: bool
    stdout: str
    stderr: str
    timed_out: bool
    exit_code: int = 0


def _uid_gid() -> tuple[int, int]:
    # Windows has no uid; inside the container any non-root id works
    return (os.getuid(), os.getgid()) if hasattr(os, "getuid") else (1000, 1000)


def _flags() -> list[str]:
    uid, gid = _uid_gid()
    return ["--network", "none", "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--memory", "512m", "--memory-swap", "512m", "--cpus", "1", "--pids-limit", "128",
            "--ulimit", "fsize=104857600",  # 100 MB per file
            "--tmpfs", "/tmp:size=64m",
            "--tmpfs", f"/work:rw,exec,size={WORK_SIZE},uid={uid},gid={gid},mode=0700",
            "--user", f"{uid}:{gid}", "--label", LABEL, "-w", "/work"]


def _limited(cmd: list[str], timeout: int) -> list[str]:
    """Time limit enforced inside the container, so it holds even if the host side is killed."""
    return ["timeout", "-k", str(KILL_GRACE), str(timeout), *cmd]


def installed_packages() -> list[str]:
    """Extra pip packages baked into the current sandbox image (see app/packages.py)."""
    try:
        names = json.loads(PACKAGES_FILE.read_text())
    except (FileNotFoundError, ValueError):
        return []
    # the file feeds a Dockerfile RUN line: keep only plain package names
    return sorted(n for n in names if isinstance(n, str) and PACKAGE_NAME.fullmatch(n)) if isinstance(names, list) else []


def image_for(packages: list[str]) -> str:
    """The base image, or a derived one with these packages installed (tag = hash of the sorted list)."""
    if not packages:
        return IMAGE
    digest = hashlib.sha1(" ".join([IMAGE, *sorted(packages)]).encode()).hexdigest()[:12]
    return f"itm-sandbox-pkgs:{digest}"


def current_image() -> str:
    return image_for(installed_packages())


def _exists(tag: str) -> bool:
    return subprocess.run(["docker", "image", "inspect", tag], capture_output=True, timeout=30).returncode == 0


def build_with_packages(packages: list[str]) -> str:
    """Build (once) the base image plus `packages`. The network is used here, at build time only:
    code that later runs in the image still has --network none."""
    tag = image_for(packages)
    if tag in _ready_images or _exists(tag):
        return tag
    # wheels only: no package's setup code runs at build time (the one moment with network)
    dockerfile = f"FROM {IMAGE}\nRUN pip install --no-cache-dir --only-binary=:all: {' '.join(packages)}\n"
    build = subprocess.run(["docker", "build", "-q", "-t", tag, "-"], input=dockerfile,
                           capture_output=True, text=True, timeout=900)
    if build.returncode != 0:
        raise SandboxUnavailable(f"pip install of {', '.join(packages)} failed: {build.stderr.strip()[-300:]}")
    return tag


def ensure_image() -> None:
    """Build the sandbox image (and its package layer) once if missing. Fails closed: no Docker, no code runs."""
    tag = current_image()
    if tag in _ready_images:
        return
    try:
        if not _exists(IMAGE):
            build = subprocess.run(["docker", "build", "-q", "-t", IMAGE, str(DOCKERFILE_DIR)],
                                   capture_output=True, text=True, timeout=600)
            if build.returncode != 0:
                raise SandboxUnavailable(f"Could not build the sandbox image: {build.stderr.strip()[-300:]}")
        if tag != IMAGE:
            build_with_packages(installed_packages())
    except FileNotFoundError as e:
        raise SandboxUnavailable("Docker is not installed. Install Docker Desktop, OrbStack or docker.io.") from e
    except subprocess.TimeoutExpired as e:
        raise SandboxUnavailable("Docker did not answer. Is Docker running?") from e
    _ready_images.add(tag)


def status() -> dict:
    """Is the sandbox on? For the Settings page. Never raises."""
    info = {"on": False, "engine": None, "image": current_image(), "image_ready": False, "error": None,
            "packages": installed_packages(),
            "network": "none", "filesystem": f"read-only, only /work writable (in memory, {WORK_SIZE}B)",
            "memory": "512 MB", "cpus": 1, "max_processes": 128, "user": "not root",
            "timeout_s": DEFAULT_TIMEOUT}
    try:
        ver = subprocess.run(["docker", "version", "--format", "{{.Server.Version}}"],
                             capture_output=True, text=True, timeout=5)
        if ver.returncode != 0:
            return {**info, "error": "Docker is installed but not running"}
        image = subprocess.run(["docker", "image", "inspect", current_image()], capture_output=True, timeout=5)
    except FileNotFoundError:
        return {**info, "error": "Docker is not installed"}
    except subprocess.TimeoutExpired:
        return {**info, "error": "Docker did not answer"}
    return {**info, "on": True, "engine": f"Docker {ver.stdout.strip()}", "image_ready": image.returncode == 0}


def _drain(stream, sink: dict) -> None:
    """Read a pipe to the end but keep at most MAX_CAPTURE bytes (a `yes` loop can't fill host RAM)."""
    for chunk in iter(lambda: stream.read(65536), b""):
        room = MAX_CAPTURE - sink["size"]
        sink["cut"] |= len(chunk) > room
        if room > 0:
            sink["parts"].append(chunk[:room])
            sink["size"] += min(len(chunk), room)
    stream.close()


def _text(sink: dict) -> str:
    text = b"".join(sink["parts"]).decode("utf-8", errors="replace")  # binary output must not crash a run
    return text + ("\n… [output over 1 MB cut]" if sink["cut"] else "")


def _call(args: list[str], stdin: bytes | None, timeout: int, on_timeout) -> RunResult:
    """Run the docker CLI with bounded output capture."""
    proc = subprocess.Popen(args, stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out, err = ({"parts": [], "size": 0, "cut": False} for _ in range(2))
    readers = [threading.Thread(target=_drain, args=(proc.stdout, out), daemon=True),
               threading.Thread(target=_drain, args=(proc.stderr, err), daemon=True)]
    for t in readers:
        t.start()
    if stdin is not None:
        try:
            proc.stdin.write(stdin)
            proc.stdin.close()
        except BrokenPipeError:
            pass  # the command exited before reading all input; its exit code says why
    try:
        code = proc.wait(timeout=timeout + HOST_BACKSTOP)
    except subprocess.TimeoutExpired:
        on_timeout()
        proc.kill()
        code = proc.wait()
    for t in readers:
        t.join(timeout=5)
    if code == DOCKER_FAILED:
        raise SandboxUnavailable(f"Docker could not start the sandbox: {_text(err).strip()[-300:]}")
    timed_out = code == TIMED_OUT or code < 0  # < 0: killed by the host backstop
    stderr = f"Timed out after {timeout}s" if timed_out else _text(err)
    return RunResult(code == 0, _text(out), stderr, timed_out, -1 if timed_out else code)


def _tar(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for name, content in files.items():
            data = content.encode("utf-8")
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), 0o644
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def run_python(files: dict[str, str], args: list[str], timeout: int = DEFAULT_TIMEOUT) -> RunResult:
    """Copy `files` into a fresh container's /work (through stdin) and run `python <args>` there."""
    ensure_image()
    name = f"itm-{uuid.uuid4().hex[:12]}"
    unpack_then_run = 'tar -xf - -C /work && exec "$@"'
    cmd = ["sh", "-c", unpack_then_run, "sh", *_limited(["python", *args], timeout)]
    kill = lambda: subprocess.run(["docker", "kill", name], capture_output=True, timeout=30)  # noqa: E731
    return _call(["docker", "run", "--rm", "-i", "--name", name, *_flags(), current_image(), *cmd],
                 _tar(files), timeout, kill)


def run_tests(tool_code: str, test_code: str, timeout: int = DEFAULT_TIMEOUT) -> RunResult:
    files = {"tool.py": tool_code, "test_tool.py": test_code}
    args = ["-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider", "test_tool.py"]
    return run_python(files, args, timeout)


class Box:
    """One long-lived container for a sandbox-mode task. Files in /work last until close()."""

    def __init__(self):
        ensure_image()
        self.name = f"itm-box-{uuid.uuid4().hex[:12]}"
        self.image = current_image()  # a box keeps the image it started with; installs need a new box
        start = subprocess.run(["docker", "run", "-d", "--rm", "--name", self.name, *_flags(), self.image,
                                "sleep", str(BOX_LIFETIME)], capture_output=True, text=True, timeout=60)
        if start.returncode != 0:
            raise SandboxUnavailable(f"Docker could not start the sandbox: {start.stderr.strip()[-300:]}")

    def exec(self, cmd: list[str], timeout: int, stdin: str | bytes | None = None) -> RunResult:
        args = ["docker", "exec", *(["-i"] if stdin is not None else []), self.name, *_limited(cmd, timeout)]
        data = stdin.encode("utf-8") if isinstance(stdin, str) else stdin
        return _call(args, data, timeout, self.close)

    def close(self) -> None:
        """Stop the container; --rm removes it together with its in-memory /work."""
        subprocess.run(["docker", "kill", self.name], capture_output=True, timeout=30)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


if __name__ == "__main__":
    print(run_python({"a.py": "print(2 + 2)"}, ["a.py"]))
    print(run_tests("def add(a, b):\n    return a + b\n",
                    "from tool import add\n\ndef test_add():\n    assert add(1, 2) == 3\n"))
