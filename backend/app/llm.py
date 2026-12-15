"""Single entry point for LLM calls: disk cache, rate-limit retries, call counters, FakeLLM for tests."""
import hashlib
import json
import re
import time
from contextvars import ContextVar

import httpx
from openai import OpenAI, RateLimitError

from app import config

CACHE_DIR = config.DATA_DIR / "llm_cache"
RETRY_DELAYS = [5, 15, 30]  # seconds; free tier is 20 req/min

calls_made = 0      # real network calls (these cost quota), whole process
logical_calls = 0   # every chat() call, including cache hits and FakeLLM replies, whole process
_active: ContextVar[tuple] = ContextVar("llm_call_counts", default=())


class CallCount:
    """LLM calls made by one run only, even while other runs overlap (each run has its own context:
    the WebSocket worker thread, and the LangGraph nodes it runs, which copy that context)."""

    def __init__(self):
        self.logical = 0
        self.real = 0
        self._token = _active.set(_active.get() + (self,))

    def stop(self) -> None:
        _active.reset(self._token)


def _count(kind: str) -> None:
    for c in _active.get():
        setattr(c, kind, getattr(c, kind) + 1)

_client = None
_fake = None


class FakeLLM:
    """Scripted replies for tests. Each reply is a string or a function(messages) -> str."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.seen = []  # messages of every call, so tests can assert on prompts

    def __call__(self, messages):
        self.seen.append(messages)
        if not self.replies:
            raise AssertionError("FakeLLM ran out of scripted replies")
        reply = self.replies.pop(0)
        return reply(messages) if callable(reply) else reply


def set_fake(fake):
    """Route all chat() calls to a FakeLLM (or back to the real API with None)."""
    global _fake
    _fake = fake


def _cache_path(messages, temperature):
    key = json.dumps([config.LLM_MODEL, messages, temperature], sort_keys=True)
    return CACHE_DIR / (hashlib.sha256(key.encode()).hexdigest() + ".txt")


def _real_call(messages, temperature):
    global _client, calls_made
    if not config.LLM_API_KEY or config.LLM_API_KEY == "your-key-here":
        raise RuntimeError("LLM_API_KEY is not set in backend/.env")
    if _client is None:
        _client = OpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY)
    for delay in RETRY_DELAYS + [None]:
        try:
            calls_made += 1  # failed requests also count against the free quota
            _count("real")
            resp = _client.chat.completions.create(
                model=config.LLM_MODEL, messages=messages, temperature=temperature
            )
            return resp.choices[0].message.content or ""
        except RateLimitError:
            if delay is None:
                raise
            time.sleep(delay)


def chat(messages, temperature=0.2) -> str:
    global logical_calls
    logical_calls += 1
    _count("logical")
    if _fake is not None:
        return _fake(messages)
    path = _cache_path(messages, temperature)
    if config.LLM_CACHE and path.exists():
        return path.read_text()
    text = _real_call(messages, temperature)
    if config.LLM_CACHE:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return text


def extract_code(text: str) -> str:
    """Return the first fenced code block, or the whole text if there is none."""
    m = re.search(r"```(?:python|py)?\s*\n(.*?)```", text, re.S)
    return (m.group(1) if m else text).strip()


def extract_json(text: str):
    """Parse JSON from a reply that may wrap it in prose or ```json fences. Raises ValueError."""
    m = re.search(r"```(?:json)?\s*\n(.*?)```", text, re.S)
    candidate = m.group(1) if m else text
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        pass
    start = candidate.find("{")
    if start == -1:
        raise ValueError(f"No JSON object in reply: {text[:200]}")
    try:
        obj, _ = json.JSONDecoder().raw_decode(candidate[start:])
        return obj
    except json.JSONDecodeError as e:
        raise ValueError(f"Bad JSON in reply: {e}") from e


def quota():
    """Remaining OpenRouter free-model requests today (None if unknown). Never prints the key."""
    if "openrouter.ai" not in config.LLM_BASE_URL:  # never send another provider's key to OpenRouter
        return {"error": "quota check is only available for OpenRouter"}
    try:
        r = httpx.get(
            "https://openrouter.ai/api/v1/key",
            headers={"Authorization": f"Bearer {config.LLM_API_KEY}"},
            timeout=10,
        )
        r.raise_for_status()
        data = r.json().get("data", {})
        return {k: v for k, v in data.items() if "request" in k or "limit" in k or "usage" in k}
    except Exception as e:  # quota check is advisory; report, don't crash
        return {"error": str(e)}


if __name__ == "__main__":
    print("model:", config.LLM_MODEL, "| quota:", quota())
    print("reply:", chat([{"role": "user", "content": "Reply with exactly: hello from IT Management"}]))
    print("real calls:", calls_made, "| logical calls:", logical_calls)
