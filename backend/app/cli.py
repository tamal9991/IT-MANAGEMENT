"""Command line runner.

python -m app.cli "Normalise the dates" --input "Met on 05/03/2024" --expected "Met on 2024-03-05"
python -m app.cli --reset
"""
import argparse
import json

from app.agent.graph import run_task
from app.library import SkillLibrary

COLOURS = {"fail": "\033[31m", "pass": "\033[32m", "saved": "\033[32m", "solved": "\033[32m",
           "unsolved": "\033[31m", "error": "\033[31m"}


def parse_value(text):
    """Accept JSON (numbers, lists, quoted strings) and fall back to the raw string."""
    if text is None:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def print_event(type_, message, data):
    colour = next((c for key, c in COLOURS.items() if key in type_), "\033[34m")
    print(f"{colour}[{type_}]\033[0m {message}")


def main():
    p = argparse.ArgumentParser(description="IT Management agent CLI")
    p.add_argument("task", nargs="?")
    p.add_argument("--input")
    p.add_argument("--expected")
    p.add_argument("--library", default="live")
    p.add_argument("--reset", action="store_true", help="clear the skill library first")
    args = p.parse_args()

    if args.reset:
        SkillLibrary(args.library).reset()
        print(f"Library '{args.library}' cleared")
    if args.task:
        result = run_task(args.task, parse_value(args.input), parse_value(args.expected),
                          library=args.library, emit=print_event)
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
