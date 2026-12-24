"""Research one ASX company.

    python research.py BHP
    python research.py BHP --question "What changed in the latest production report?"
    python research.py BHP --files-only
    python research.py BHP --with api
"""
import argparse
import re
import sys
from datetime import date, datetime
from pathlib import Path

from agent.brief import to_markdown
from agent.tools import Toolbox
from agent.ways_to_run import HELP, WAYS, CantRun, cost_line

HERE = Path(__file__).parent


def task_for(ticker: str, question: str | None) -> str:
    focus = question or "What are the main things that have happened at this company in the last six months?"
    return f"Company: ASX code {ticker}\nToday's date: {date.today().isoformat()}\nFocus: {focus}"


def main() -> int:
    sys.stdout.reconfigure(errors="replace")  # some Windows terminals can't print every character
    parser = argparse.ArgumentParser(description="Write a sourced brief on one ASX company.")
    parser.add_argument("ticker", help="ASX code, such as BHP")
    parser.add_argument("--question", help="what you want to know")
    parser.add_argument("--files-only", action="store_true", help="use only the files in inbox/, no web")
    parser.add_argument("--with", dest="way", choices=WAYS, default="plan", help=HELP)
    options = parser.parse_args()

    ticker = options.ticker.upper().removesuffix(".AX")
    if not re.fullmatch(r"[A-Z0-9]{3,6}", ticker):
        parser.error("an ASX code is 3 to 6 letters or numbers")

    toolbox = Toolbox(HERE / "inbox", use_web=not options.files_only)
    try:
        result = WAYS[options.way](task_for(ticker, options.question), toolbox)
    except CantRun as problem:
        print(problem)
        return 1

    print(f"\nStopped because {result.stopped_because}.")
    print(f"{result.steps} steps, {toolbox.rejections} rejected drafts. {cost_line(options.way, result.cost)}")

    folder = HERE / "briefs"
    folder.mkdir(exist_ok=True)
    path = folder / f"{ticker}-{datetime.now():%Y-%m-%d-%H%M}.md"
    # The steps show what it tried and which pages turned it away, so keep them either way.
    steps = path.with_name(path.stem + "-steps.txt")
    steps.write_text("\n".join([*result.trace, f"Stopped because {result.stopped_because}."]) + "\n", encoding="utf-8")
    if not result.brief:
        print(f"No brief this time. The steps are in {steps.relative_to(HERE)}")
        return 1

    path.write_text(to_markdown(ticker, result.brief, toolbox.sources), encoding="utf-8")
    print(f"Saved to {path.relative_to(HERE)}, with its steps in {steps.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
