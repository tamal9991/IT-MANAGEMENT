import pytest

from app.safety import scan

SAFE = '''import re
import os


def count(text, path=None):
    """Read-only work is fine, including os.path and open() for reading."""
    if path and os.path.exists(path):
        with open(path) as f:
            text = f.read()
    return len(re.findall("x", text))
'''


def test_safe_code_passes():
    assert scan(SAFE) == ""


@pytest.mark.parametrize("code,needle", [
    ("import subprocess\ndef f(): pass", "subprocess"),
    ("import socket\ndef f(): pass", "socket"),
    ("from urllib import request\ndef f(): pass", "urllib"),
    ("import shutil\ndef f(): shutil.rmtree('/')", "shutil"),
    ("import os\ndef f(): os.system('rm -rf /')", "os.system"),
    ("import os\ndef f(p): os.remove(p)", "os.remove"),
    ("def f(s): return eval(s)", "eval"),
    ("def f(s): exec(s)", "exec"),
    ("def f(): __import__('os')", "__import__"),
    ("def f(p): open(p, 'w').write('x')", "open() for writing"),
    ("def f(p): open(p, mode='a')", "open() for writing"),
])
def test_dangerous_code_is_blocked(code, needle):
    assert needle in scan(code)
