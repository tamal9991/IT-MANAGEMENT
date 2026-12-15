"""Auto mode: one LLM call reads the message and picks how to handle it.

chat     a greeting or a question about the agent      -> answered directly (the router writes the reply)
tool     a repeatable job on data that is given         -> the learning agent (find, write or reuse a tool)
sandbox  needs files, running code/tests, many steps,   -> the shell agent in Docker
         or data from the internet

Whether the user attached input is a strong hint, not a rule: "fix this code and run the tests" has input
but needs the sandbox; "count failed logins in: <log line>" has no input but is a tool job.
"""
from app import llm

ROUTES = ("chat", "tool", "sandbox")
MAX_TOOLS_SHOWN = 30

SYSTEM = """You route requests for "IT Management", a self-improving AI agent for IT and security work.
Pick ONE route:
- "chat": greetings, small talk, or questions about you (what you can do, how you learn, which tools you
  have). Also write the reply: short, friendly, factual, using the facts below.
- "tool": a repeatable data job on text that is given (parse, count, extract, scan, convert, summarise a
  log, code or data). The agent writes a tested Python tool once and reuses it next time.
- "sandbox": the job needs to create or run files, run code or tests, debug, build something in several
  steps, or download data from the internet (URLs, APIs, web pages).
Hint: input attached usually means "tool"; no input and a job to do usually means "sandbox"; but follow
what the request actually needs.
Reply with JSON only: {"route": "chat"|"tool"|"sandbox", "reason": "<under 12 words>", "reply": "<only for chat>"}"""


def _facts(tools: list[str]) -> str:
    shown = ", ".join(tools[:MAX_TOOLS_SHOWN]) or "none yet"
    return (f"Facts: you have {len(tools)} saved tools ({shown}). In the sandbox you can run shell commands, "
            "read and write files, run Python and pytest, and download public web pages. You learn a new "
            "tool when none fits, test it with pytest, save it, and reuse it next time.")


def messages(task: str, has_input: bool, tools: list[str]) -> list[dict]:
    user = f"{_facts(tools)}\n\nInput attached: {'yes' if has_input else 'no'}\nRequest: {task}"
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


def pick(task: str, has_input: bool, tools: list[str]) -> dict:
    """{"route", "reason", "reply"}. An unreadable reply falls back to the hint, never to chat."""
    reply = llm.chat(messages(task, has_input, tools), temperature=0)
    try:
        data = llm.extract_json(reply)
        route = data.get("route") if isinstance(data, dict) else None
    except ValueError:
        data, route = {}, None
    if route not in ROUTES or (route == "chat" and not str(data.get("reply", "")).strip()):
        route = "tool" if has_input else "sandbox"
        return {"route": route, "reason": "router reply unreadable, used the input hint", "reply": ""}
    return {"route": route, "reason": str(data.get("reason", ""))[:200], "reply": str(data.get("reply", ""))}
