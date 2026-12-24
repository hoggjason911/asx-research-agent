"""Research one listed company.

    python research.py BHP                  a code on its own means the ASX
    python research.py NASDAQ:AAPL          anywhere else, put the exchange first
    python research.py BHP --question "What changed in the latest production report?"
    python research.py BHP --files-only
    python research.py BHP --with api
"""
import argparse
import sys
from pathlib import Path

from agent.company import read_code
from agent.runs import save, task_for
from agent.tools import Toolbox
from agent.ways_to_run import HELP, WAYS, CantRun, cost_line

HERE = Path(__file__).parent


def main() -> int:
    sys.stdout.reconfigure(errors="replace")  # some Windows terminals can't print every character
    parser = argparse.ArgumentParser(description="Write a sourced brief on one listed company.")
    parser.add_argument("code", help="such as BHP for the ASX, or NASDAQ:AAPL for another exchange")
    parser.add_argument("--name", default="", help="the company's name, if you want to be sure")
    parser.add_argument("--question", help="what you want to know")
    parser.add_argument("--files-only", action="store_true", help="use only the files in inbox/, no web")
    parser.add_argument("--with", dest="way", choices=WAYS, default="plan", help=HELP)
    options = parser.parse_args()
    try:
        company = read_code(options.code, options.name)
    except ValueError as error:
        parser.error(str(error))

    toolbox = Toolbox(HERE / "inbox", use_web=not options.files_only)
    try:
        result = WAYS[options.way](task_for(company, options.question), toolbox)
    except CantRun as problem:
        print(problem)
        return 1

    print(f"\nStopped because {result.stopped_because}.")
    print(f"{result.steps} steps, {toolbox.rejections} rejected drafts. {cost_line(options.way, result.cost)}")
    path = save(company, result, options.way, options.question)
    if not result.brief:
        print(f"No brief this time. The steps are in {path.relative_to(HERE)}")
        return 1
    print(f"Saved to {path.relative_to(HERE)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
