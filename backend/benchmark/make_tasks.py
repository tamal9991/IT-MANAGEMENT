"""Builds train_tasks.json and eval_tasks.json: 2 IT-ops + 3 developer task families.
Expected values come from reference.py, never typed by hand.

python -m benchmark.make_tasks
"""
import json
from pathlib import Path

from benchmark import reference as ref

HERE = Path(__file__).parent


# --- input builders (keep the task data readable) ------------------------------

def ssh_log(host: str, entries: list[tuple]) -> str:
    """entries: (kind, user, ip). F = failed, FI = failed invalid user, A = accepted, C = noise."""
    text = {
        "F": "Failed password for {u} from {ip} port {p} ssh2",
        "FI": "Failed password for invalid user {u} from {ip} port {p} ssh2",
        "A": "Accepted password for {u} from {ip} port {p} ssh2",
        "C": "Connection closed by {ip} port {p} [preauth]",
    }
    return "\n".join(
        f"Dec 14 03:{i:02d}:{(i * 7) % 60:02d} {host} sshd[{4000 + i}]: " + text[k].format(u=u, ip=ip, p=50000 + i)
        for i, (k, u, ip) in enumerate(entries))


def df_output(rows: list[tuple]) -> str:
    """rows: (device, size, used, avail, use_percent, mount)."""
    lines = ["Filesystem      Size  Used Avail Use% Mounted on"]
    lines += [f"{d:<15} {s:>5} {u:>5} {a:>5} {p:>3}% {m}" for d, s, u, a, p, m in rows]
    return "\n".join(lines)


def traceback(frames: list[tuple], last_line: str) -> str:
    """frames: (file, line, function, code) from outermost to innermost."""
    lines = ["Traceback (most recent call last):"]
    for file, line, func, code in frames:
        lines += [f'  File "{file}", line {line}, in {func}', f"    {code}"]
    return "\n".join(lines + [last_line])


TB = "Return a dict with keys exception, message, file and line (an int) for the innermost frame."
CC = "Ignore the optional (scope) and the ! marker, and skip lines that are not conventional commits."

# (key, family, split, task text, input, reference function, extra reference args)
SPECS = [
    # 1. failed SSH logins per IP
    ("ssh_t1", "ssh_failed", "train", "Count failed SSH login attempts per source IP in this auth.log. Return a dict mapping IP to count.",
     ssh_log("srv", [("F", "root", "203.0.113.7"), ("F", "root", "203.0.113.7"), ("A", "deploy", "10.0.0.5"),
                     ("FI", "admin", "198.51.100.23"), ("F", "root", "203.0.113.7")]), ref.failed_ssh_by_ip, {}),
    ("ssh_t2", "ssh_failed", "train", "Parse these sshd log lines and report how many failed password attempts came from each IP address (dict ip -> count).",
     ssh_log("db01", [("FI", "test", "45.33.12.8"), ("C", "", "45.33.12.8"), ("F", "postgres", "45.33.12.8"),
                      ("F", "ubuntu", "192.0.2.10")]), ref.failed_ssh_by_ip, {}),
    ("ssh_e1", "ssh_failed", "eval", "Which IPs are brute-forcing our server? Tally the failed password attempts per IP from these sshd logs.",
     ssh_log("web01", [("FI", "oracle", "192.0.2.44"), ("FI", "oracle", "192.0.2.44"), ("A", "admin", "10.1.1.9"),
                       ("F", "ubuntu", "45.33.12.8")]), ref.failed_ssh_by_ip, {}),
    ("ssh_e2", "ssh_failed", "eval", "Security review: from this secure log, build a per-IP count of failed SSH authentications.",
     ssh_log("mail", [("F", "root", "185.220.101.4"), ("C", "", "185.220.101.4"), ("F", "root", "185.220.101.4"),
                      ("FI", "guest", "91.240.118.2"), ("F", "root", "185.220.101.4"), ("A", "ops", "10.0.0.8")]),
     ref.failed_ssh_by_ip, {}),
    ("ssh_e3", "ssh_failed", "eval", "How many times did each remote address fail to log in over SSH? Use this auth log and return {ip: failures}.",
     ssh_log("vpn", [("A", "alice", "10.8.0.2"), ("FI", "pi", "61.177.172.9"), ("FI", "user", "61.177.172.9"),
                     ("F", "alice", "10.8.0.3")]), ref.failed_ssh_by_ip, {}),
    # 2. disk usage alerts from df -h
    ("disk_t1", "disk_alert", "train", "From this df -h output, list the mount points using more than 80% of their disk, highest usage first.",
     df_output([("/dev/sda1", "50G", "45G", "5.0G", 90, "/"), ("/dev/sda2", "200G", "90G", "110G", 45, "/home"),
                ("/dev/sdb1", "500G", "420G", "80G", 84, "/var/lib/docker"), ("/dev/sdc1", "1.0T", "830G", "194G", 81, "/backup")]),
     ref.disk_alerts, {"threshold": 80}),
    ("disk_t2", "disk_alert", "train", "Which filesystems in this df -h report are above 90% full? Return their mount points sorted by usage, highest first.",
     df_output([("/dev/nvme0n1p2", "100G", "95G", "5.0G", 95, "/"), ("/dev/nvme1n1", "2.0T", "1.8T", "200G", 91, "/data"),
                ("tmpfs", "7.8G", "0", "7.8G", 0, "/dev/shm"), ("/dev/nvme0n1p1", "512M", "460M", "52M", 90, "/boot")]),
     ref.disk_alerts, {"threshold": 90}),
    ("disk_e1", "disk_alert", "eval", "Raise an alert for every mount point over 75% used in this df output; return the mount points, most full first.",
     df_output([("/dev/sda1", "30G", "24G", "6.0G", 80, "/"), ("/dev/sdb1", "1.0T", "980G", "44G", 96, "/srv/media"),
                ("/dev/sdc1", "250G", "100G", "150G", 40, "/opt")]), ref.disk_alerts, {"threshold": 75}),
    ("disk_e2", "disk_alert", "eval", "Storage check: return the mount points whose Use% exceeds 85, ordered from fullest to least full.",
     df_output([("/dev/xvda1", "20G", "18G", "2.0G", 88, "/"), ("/dev/xvdf", "100G", "86G", "14G", 86, "/var/log"),
                ("/dev/xvdg", "500G", "490G", "10G", 98, "/var/lib/mysql"), ("/dev/xvdh", "50G", "42G", "8.0G", 85, "/tmp")]),
     ref.disk_alerts, {"threshold": 85}),
    ("disk_e3", "disk_alert", "eval", "List mounts that are more than 60% full according to this df -h output, highest usage first.",
     df_output([("/dev/sda1", "100G", "61G", "39G", 61, "/"), ("/dev/sda3", "400G", "100G", "300G", 25, "/home"),
                ("/dev/sdb1", "2.0T", "1.5T", "500G", 75, "/archive")]), ref.disk_alerts, {"threshold": 60}),
    # 3. Python traceback triage
    ("tb_t1", "traceback", "train", f"Triage this Python traceback. {TB}",
     traceback([("app/main.py", 42, "<module>", "run()"), ("app/main.py", 30, "run", "total = compute(items)"),
                ("app/billing.py", 17, "compute", 'return sum(i["price"] for i in items) / len(items)')],
               "ZeroDivisionError: division by zero"), ref.parse_traceback, {}),
    ("tb_t2", "traceback", "train", f"Where did this crash happen and why? {TB}",
     traceback([("services/api.py", 120, "handle", "user = load_user(req)"),
                ("services/auth.py", 88, "load_user", 'return cache[req["user_id"]]')],
               "KeyError: 'user_id'"), ref.parse_traceback, {}),
    ("tb_e1", "traceback", "eval", f"Summarise this error log from production. {TB}",
     traceback([("worker.py", 12, "main", "sync()"), ("/usr/lib/python3.12/site-packages/requests/api.py", 73, "get", "return request('get', url)"),
                ("/usr/lib/python3.12/site-packages/requests/adapters.py", 519, "send", "raise ConnectionError(e, request=request)")],
               "requests.exceptions.ConnectionError: HTTPSConnectionPool(host='api.example.com', port=443): Max retries exceeded"),
     ref.parse_traceback, {}),
    ("tb_e2", "traceback", "eval", f"My import script failed. Extract the key facts from the stack trace. {TB}",
     traceback([("scripts/import_csv.py", 27, "<module>", "qty = int(row[2])")],
               "ValueError: invalid literal for int() with base 10: 'abc'"), ref.parse_traceback, {}),
    ("tb_e3", "traceback", "eval", f"Parse this exception report for the bug tracker. {TB}",
     traceback([("manage.py", 8, "<module>", "main()"), ("reports/build.py", 55, "main", "total = add(base, extra)"),
                ("utils/math_helpers.py", 5, "add", "return a + b")],
               "TypeError: unsupported operand type(s) for +: 'int' and 'str'"), ref.parse_traceback, {}),
    # 4. changelog from conventional commits
    ("cl_t1", "changelog", "train", f"Group these conventional commit messages by type into a dict of type -> list of descriptions, keeping their order. {CC}",
     ["feat(auth): add OAuth login", "fix: handle empty cart", "docs: update README", "feat!: drop Python 3.8 support", "Merge branch 'main'"],
     ref.group_commits, {}),
    ("cl_t2", "changelog", "train", f"Build release-notes sections from these commits: a dict mapping each commit type to its descriptions in order. {CC}",
     ["fix(ui): button overlap on mobile", "chore: bump deps", "fix: null check in parser", "perf(db): add index on email"],
     ref.group_commits, {}),
    ("cl_e1", "changelog", "eval", f"Prepare the changelog for v2.3: bucket these git log subjects by commit type (type -> descriptions, original order). {CC}",
     ["feat(search): fuzzy matching", "test: cover pagination", "fix(search): crash on empty query", "WIP stuff", "feat: dark mode"],
     ref.group_commits, {}),
    ("cl_e2", "changelog", "eval", f"Categorise this sprint's commits by conventional-commit type, returning a dict of type to descriptions in order. {CC}",
     ["refactor(core)!: split engine module", "ci: cache pip downloads", "fix: typo in error message", "Revert 'oops'"],
     ref.group_commits, {}),
    ("cl_e3", "changelog", "eval", f"Turn these commit subjects into grouped release notes: dict of type -> list of descriptions, original order. {CC}",
     ["feat(api): add /health endpoint", "feat(api): rate limiting", "docs(api): document auth", "fix(api)!: return 404 not 500"],
     ref.group_commits, {}),
    # 5. semantic version sorting
    ("ver_t1", "semver", "train", "Sort these semantic version strings from oldest to newest (compare MAJOR.MINOR.PATCH numerically, keep the strings as given).",
     ["1.10.0", "1.2.3", "1.2.10", "0.9.1", "2.0.0"], ref.sort_versions, {}),
    ("ver_t2", "semver", "train", "Order these release tags newest first by semantic version (numeric MAJOR.MINOR.PATCH, keep the original strings).",
     ["v3.1.0", "v3.0.12", "v10.0.0", "v3.0.2"], ref.sort_versions, {"descending": True}),
    ("ver_e1", "semver", "eval", "Which order were these package versions released in? Sort them ascending by semver, keeping the strings unchanged.",
     ["4.0.0", "3.11.2", "3.9.18", "3.11.10", "3.12.0"], ref.sort_versions, {}),
    ("ver_e2", "semver", "eval", "List these Docker image tags with the newest semantic version first (numeric comparison, original strings).",
     ["v1.0.9", "v1.0.10", "v0.99.0", "v1.1.0"], ref.sort_versions, {"descending": True}),
    ("ver_e3", "semver", "eval", "Put these dependency versions in ascending semantic-version order (numeric MAJOR.MINOR.PATCH, strings unchanged).",
     ["2.31.0", "2.4.1", "2.28.2", "2.4.0", "10.0.0"], ref.sort_versions, {}),
]


def build():
    out = {"train": [], "eval": []}
    for key, family, split, task, input_, fn, extra in SPECS:
        out[split].append({"key": key, "family": family, "task": task, "input": input_,
                           "expected": fn(input_, **extra)})
    for split, tasks in out.items():
        (HERE / f"{split}_tasks.json").write_text(json.dumps(tasks, indent=2))
        print(f"{split}: {len(tasks)} tasks")
    return out


if __name__ == "__main__":
    build()
