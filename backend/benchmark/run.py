"""Cold vs trained benchmark.

cold:    each eval task starts from an EMPTY library (learning on).
trained: learn from train_tasks.json into `bench_train`, then run the eval tasks against it.

python -m benchmark.run --mode cold|trained|all [--yes]
"""
import argparse
import json
import sys
import uuid
from pathlib import Path

from app import db, llm
from app.agent.graph import run_task
from app.library import SkillLibrary

HERE = Path(__file__).parent
# Rough real-call budget per task (a cold task writes a tool: ~1 write + 1 attempt, plus rewrites)
CALLS_COLD, CALLS_TRAIN, CALLS_TRAINED = 4, 4, 1.5


def load(split: str) -> list[dict]:
    return json.loads((HERE / f"{split}_tasks.json").read_text())


def run_one(t: dict, library: str, mode: str, run_id: str) -> dict:
    r = run_task(t["task"], t["input"], t["expected"], library=library, mode=mode, run_id=run_id)
    row = {"key": t["key"], "family": t["family"], "task": t["task"], "solved": r["status"] == "solved",
           "attempts": r["attempts"], "llm_calls": r["llm_calls"], "real_calls": r["real_calls"],
           "duration_ms": r["duration_ms"]}
    print(f"  {t['key']:10s} {'SOLVED ' if row['solved'] else 'FAILED '} attempts={row['attempts']} "
          f"llm_calls={row['llm_calls']} real={row['real_calls']} {row['duration_ms'] / 1000:.1f}s", flush=True)
    return row


def run_cold(evals: list[dict]) -> list[dict]:
    run_id, lib, rows = uuid.uuid4().hex[:8], SkillLibrary("bench_cold"), []
    print(f"COLD run {run_id}: empty library before every task")
    for t in evals:
        lib.reset()
        rows.append(run_one(t, lib.name, "bench_cold", run_id))
        db.add_bench_result(run_id, "bench_cold", rows[-1])
    lib.reset()
    return rows


def run_trained(trains: list[dict], evals: list[dict]) -> list[dict]:
    run_id, lib, rows = uuid.uuid4().hex[:8], SkillLibrary("bench_train"), []
    lib.reset()
    print(f"TRAINING into '{lib.name}' ({len(trains)} tasks)")
    for t in trains:
        run_one(t, lib.name, "bench_train", run_id)
    print(f"TRAINED run {run_id}: {len(lib.all())} skills in library")
    for t in evals:
        rows.append(run_one(t, lib.name, "bench_trained", run_id))
        db.add_bench_result(run_id, "bench_trained", rows[-1])
    return rows


def summary(name: str, rows: list[dict]) -> None:
    if not rows:
        return
    n = len(rows)
    print(f"{name:8s} solved {sum(r['solved'] for r in rows)}/{n}  "
          f"avg attempts {sum(r['attempts'] for r in rows) / n:.2f}  "
          f"avg LLM calls {sum(r['llm_calls'] for r in rows) / n:.2f}  "
          f"avg time {sum(r['duration_ms'] for r in rows) / n / 1000:.1f}s")


def check_quota(estimate: int, assume_yes: bool) -> None:
    q = llm.quota().get("free_model_daily_requests") or {}
    remaining = q.get("remaining")
    print(f"Estimated real LLM calls: ~{estimate} (cache hits cost nothing). Remaining free quota today: {remaining}")
    if isinstance(remaining, int) and estimate > remaining:
        sys.exit("Estimate exceeds remaining quota: stopping. Run one mode at a time or wait for the reset.")
    if not assume_yes and input("Continue? [y/N] ").strip().lower() != "y":
        sys.exit("Cancelled")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["cold", "trained", "all"], default="all")
    p.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    args = p.parse_args()

    trains, evals = load("train"), load("eval")
    do_cold, do_trained = args.mode in ("cold", "all"), args.mode in ("trained", "all")
    estimate = (CALLS_COLD * len(evals) if do_cold else 0) + \
               ((CALLS_TRAIN * len(trains) + CALLS_TRAINED * len(evals)) if do_trained else 0)
    check_quota(int(estimate), args.yes)

    real0 = llm.calls_made
    cold = run_cold(evals) if do_cold else []
    trained = run_trained(trains, evals) if do_trained else []
    print("\n=== SUMMARY ===")
    summary("cold", cold)
    summary("trained", trained)
    print(f"Real API calls used: {llm.calls_made - real0}")


if __name__ == "__main__":
    main()
