"""Real Docker: the 4 tools work, and the sandbox walls hold."""
import getpass

import pytest

from app import workspace
from app.workspace import ToolError


@pytest.fixture
def ws():
    ws = workspace.create()
    yield ws
    workspace.close(ws)


def test_write_read_list_roundtrip(ws):
    assert workspace.write_file(ws, "src/hello.py", "print('hi')\n")["exit_code"] == 0
    assert workspace.read_file(ws, "src/hello.py")["stdout"] == "print('hi')\n"
    assert "hello.py" in workspace.list_dir(ws, "src")["stdout"]
    assert workspace.run_shell(ws, "python src/hello.py")["stdout"] == "hi\n"


def test_files_persist_between_commands(ws):
    workspace.run_shell(ws, "echo 42 > n.txt")
    assert workspace.run_shell(ws, "cat n.txt")["stdout"] == "42\n"


@pytest.mark.parametrize("bad", ["../x", "a/../../x", "/etc/passwd", "/workspace/x", ""])
def test_path_escape_refused(ws, bad):
    with pytest.raises(ToolError):
        workspace.read_file(ws, bad)


def test_work_prefix_allowed():
    assert workspace.safe_path("/work/a/b.txt") == "a/b.txt"


def test_dash_filename_is_just_a_file(ws):
    workspace.write_file(ws, "-rf", "x")
    assert workspace.read_file(ws, "-rf")["stdout"] == "x"


def test_cannot_write_outside_work(ws):
    res = workspace.run_shell(ws, "touch /etc/pwned || touch /usr/pwned")
    assert res["exit_code"] != 0 and "Read-only file system" in res["stderr"]


def test_no_network(ws):
    code = "import socket; socket.create_connection(('1.1.1.1', 53), timeout=3)"
    res = workspace.run_shell(ws, f'python -c "{code}"')
    assert res["exit_code"] != 0 and "Network is unreachable" in res["stderr"]


def test_symlink_cannot_reach_host_files(ws):
    # the link resolves inside the container, so the host's /etc/passwd (with this user) is never read
    workspace.run_shell(ws, "ln -s /etc/passwd leak")
    assert getpass.getuser() not in workspace.read_file(ws, "leak")["stdout"]


def test_no_host_secrets_in_env(ws, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY_PROBE", "secret")
    assert "LLM_API_KEY_PROBE" not in workspace.run_shell(ws, "env")["stdout"]


def test_runaway_command_killed(ws, monkeypatch):
    monkeypatch.setattr(workspace, "SHELL_TIMEOUT", 3)
    res = workspace.run_shell(ws, "sleep 999")
    assert res["timed_out"]
    procs = workspace.run_shell(ws, "cat /proc/[0-9]*/cmdline | tr '\\0' ' '")["stdout"]
    assert "sleep 999" not in procs  # killed inside the container, not just on the host side


def test_output_is_truncated(ws):
    res = workspace.run_shell(ws, "python -c \"print('x' * 10000)\"")
    assert len(res["stdout"]) < 4200 and "earlier chars cut" in res["stdout"]


def test_call_validates(ws):
    with pytest.raises(ToolError, match="unknown tool"):
        workspace.call(ws, "rm_rf", {})
    with pytest.raises(ToolError, match="needs content"):
        workspace.call(ws, "write_file", {"path": "a"})
    assert workspace.call(ws, "list_dir", {})["exit_code"] == 0


def test_self_check_all_pass():
    checks = workspace.self_check()
    assert len(checks) == 7 and all(c["ok"] for c in checks if c["key"] != "fetch_url"), checks


def test_binary_output_does_not_crash(ws):
    res = workspace.run_shell(ws, "head -c 200 /dev/urandom")
    assert res["exit_code"] == 0 and isinstance(res["stdout"], str)


def test_disk_is_capped_in_memory(ws):
    # /work is a 256 MB in-memory disk: writing more fails inside the box, the host disk is never touched
    one_file = workspace.run_shell(ws, "head -c 150000000 /dev/zero > big")
    assert "File size limit exceeded" in one_file["stderr"]  # 100 MB per file
    many = workspace.run_shell(ws, "for i in 1 2 3; do head -c 95000000 /dev/zero > f$i; done")
    assert "No space left" in many["stderr"]  # 256 MB in total


def test_files_are_gone_after_close():
    ws = workspace.create()
    workspace.write_file(ws, "a.txt", "x")
    workspace.close(ws)
    with pytest.raises(ToolError, match="closed"):
        workspace.read_file(ws, "a.txt")
