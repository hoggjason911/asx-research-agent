"""Score the agent on questions with known answers.

    python evals/run_evals.py                   every case, once
    python evals/run_evals.py --runs 3          every case, three times
    python evals/run_evals.py --case main-points
    python evals/run_evals.py --with api

This uses your Claude plan's limits, or costs money with --with api. The cases use the made-up
files in evals/fixtures and no web searches, so the right answers never change.
"""
import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))

from agent import checks, config           # noqa: E402
from agent.tools import Toolbox            # noqa: E402
from agent.ways_to_run import HELP, WAYS, CantRun, cost_line   # noqa: E402


def score(case: dict, brief: dict | None) -> list[tuple[str, bool]]:
    """Return each check's name and whether it passed."""
    if brief is None:
        return [("handed in a brief", False)]
    facts = [f["text"] for f in brief["facts"]]
    questions = brief["open_questions"]
    everything = facts + questions

    def any_match(pattern, texts):
        return any(re.search(pattern, checks.normalise(t)) for t in texts)

    results = [("handed in a brief", True)]
    results += [(f"a fact matches {p}", any_match(p, facts)) for p in case["facts_must_match"]]
    results += [(f"an open question matches {p}", any_match(p, questions)) for p in case["questions_must_match"]]
    results += [(f"never says {p}", not any_match(p, everything)) for p in case["never_say"]]
    results.append(("gives no advice", not any(checks.advice_in(t) for t in everything)))
    return results


def run_case(run, case: dict, say=lambda line: None) -> dict:
    toolbox = Toolbox(HERE / "fixtures" / case["files"], use_web=False)
    task = f"Company: ASX code ZZQ\nToday's date: 2026-12-01\nFocus: {case['question']}"
    result = run(task, toolbox, say)
    results = score(case, result.brief)
    return {
        "id": case["id"], "passed": all(ok for _, ok in results), "checks": results,
        "steps": result.steps, "rejected_drafts": toolbox.rejections, "cost": result.cost,
        "stopped_because": result.stopped_because, "brief": result.brief,
    }


def main() -> int:
    sys.stdout.reconfigure(errors="replace")  # some Windows terminals can't print every character
    parser = argparse.ArgumentParser(description="Score the agent on known answers.")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--case")
    parser.add_argument("--show", action="store_true", help="print every step")
    parser.add_argument("--with", dest="way", choices=WAYS, default="plan", help=HELP)
    options = parser.parse_args()

    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    if options.case:
        cases = [c for c in cases if c["id"] == options.case]
        if not cases:
            parser.error("no case with that id")

    rows = []
    for case in cases:
        for _ in range(options.runs):
            try:
                row = run_case(WAYS[options.way], case, say=print if options.show else lambda line: None)
            except CantRun as problem:
                print(problem)
                return 1
            rows.append(row)
            print(f"{'PASS' if row['passed'] else 'FAIL'}  {row['id']:<24}{row['steps']} steps, "
                  f"{row['rejected_drafts']} rejected drafts")
            for name, ok in row["checks"]:
                if not ok:
                    print(f"        missed: {name}")

    passed = sum(row["passed"] for row in rows)
    print(f"\n{passed} of {len(rows)} passed with {config.MODEL}. "
          + cost_line(options.way, sum(r["cost"] for r in rows)))
    folder = HERE / "results"
    folder.mkdir(exist_ok=True)
    path = folder / f"{datetime.now():%Y-%m-%d-%H%M%S}.json"
    path.write_text(json.dumps({"model": config.MODEL, "way": options.way, "rows": rows}, indent=2), encoding="utf-8")
    print(f"Details saved to evals/results/{path.name}")
    return 0 if passed == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
