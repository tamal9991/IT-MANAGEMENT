"""Is the agent's output correct? Deterministic compare when `expected` is known, else an LLM judge."""
import json

from app import llm
from app.agent import prompts

FLOAT_TOL = 1e-6


def matches(actual, expected) -> bool:
    """Strings: strip. Numbers: 1e-6 tolerance. Lists/dicts: compared element by element."""
    if isinstance(expected, str) and isinstance(actual, str):
        return actual.strip() == expected.strip()
    num = (int, float)
    if isinstance(expected, num) and isinstance(actual, num) and not isinstance(actual, bool):
        return abs(actual - expected) <= FLOAT_TOL
    if isinstance(expected, list) and isinstance(actual, list):
        return len(actual) == len(expected) and all(map(matches, actual, expected))
    if isinstance(expected, dict) and isinstance(actual, dict):
        return actual.keys() == expected.keys() and all(matches(actual[k], expected[k]) for k in expected)
    return json.dumps(actual, sort_keys=True) == json.dumps(expected, sort_keys=True)


def judge(task: str, input_, output) -> tuple[bool, str]:
    """LLM judge for tasks without an expected value. A broken reply counts as 'not correct'."""
    reply = llm.chat(prompts.judge_messages(task, input_, output), temperature=0)
    try:
        data = llm.extract_json(reply)
        return bool(data.get("correct")), str(data.get("reason", ""))
    except (ValueError, AttributeError) as e:
        return False, f"judge reply unreadable: {e}"
