"""Reference solutions for the IT-ops and developer task families. Used ONLY by make_tasks.py to compute expected
values; the agent never sees this file."""
import re
from collections import Counter

def failed_ssh_by_ip(log: str) -> dict:
    """auth.log -> {ip: number of 'Failed password' lines} (valid and invalid users alike)."""
    return dict(Counter(re.findall(r"Failed password for .*? from (\d+\.\d+\.\d+\.\d+)", log)))


def disk_alerts(df_output: str, threshold: int) -> list[str]:
    """df -h output -> mount points with Use% strictly above threshold, fullest first."""
    rows = [line.split() for line in df_output.strip().splitlines()[1:]]
    hot = [(int(r[4].rstrip("%")), r[5]) for r in rows if int(r[4].rstrip("%")) > threshold]
    return [mount for _, mount in sorted(hot, key=lambda x: -x[0])]


def parse_traceback(tb: str) -> dict:
    """Python traceback -> exception, message, file and line of the innermost frame."""
    frames = re.findall(r'File "([^"]+)", line (\d+)', tb)
    last = [ln for ln in tb.strip().splitlines() if ln.strip()][-1].strip()
    exception, _, message = last.partition(": ")
    file, line = frames[-1]
    return {"exception": exception, "message": message, "file": file, "line": int(line)}


def group_commits(commits: list[str]) -> dict:
    """Conventional commit subjects -> {type: [descriptions]} in input order; scope and '!' dropped,
    non-conventional lines skipped."""
    out = {}
    for c in commits:
        m = re.match(r"^([a-z]+)(\([^)]*\))?!?: (.+)$", c.strip())
        if m:
            out.setdefault(m[1], []).append(m[3].strip())
    return out


def sort_versions(versions: list[str], descending: bool = False) -> list[str]:
    """Sort MAJOR.MINOR.PATCH strings (optional leading 'v') numerically; original strings kept."""
    return sorted(versions, key=lambda v: tuple(int(x) for x in v.lstrip("v").split(".")), reverse=descending)


if __name__ == "__main__":
    log = ("x sshd[1]: Failed password for root from 1.2.3.4 port 1 ssh2\n"
           "x sshd[1]: Failed password for invalid user a from 1.2.3.4 port 2 ssh2\n"
           "x sshd[2]: Accepted password for bob from 5.6.7.8 port 3 ssh2")
    assert failed_ssh_by_ip(log) == {"1.2.3.4": 2}
    df = "Filesystem Size Used Avail Use% Mounted on\n/dev/a 1G 1G 0 91% /\n/dev/b 1G 1G 0 80% /x\n/dev/c 1G 1G 0 95% /y"
    assert disk_alerts(df, 80) == ["/y", "/"]
    tb = 'Traceback:\n  File "a.py", line 3, in f\n  File "b.py", line 9, in g\nKeyError: \'x\': y'
    assert parse_traceback(tb) == {"exception": "KeyError", "message": "'x': y", "file": "b.py", "line": 9}
    assert group_commits(["feat(api)!: add x", "Merge branch", "fix: y", "feat: z"]) == {"feat": ["add x", "z"], "fix": ["y"]}
    assert sort_versions(["1.10.0", "v1.2.0", "1.9.9"]) == ["v1.2.0", "1.9.9", "1.10.0"]
    print("reference.py self-check OK")
