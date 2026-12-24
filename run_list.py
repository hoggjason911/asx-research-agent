"""Research every company in a list, one after another.

    python run_list.py                      every company in companies.csv that has no brief yet
    python run_list.py --max 3              only the next three
    python run_list.py --again              start over, even where there's already a brief
    python run_list.py --copy-to FOLDER     also put all-briefs.txt in that folder

It's safe to stop and start. Each brief is saved as soon as it's done, so running the same command
again carries on with the companies that are left. If your Claude plan's limit is reached, it stops.
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from agent.company import read_list
from agent.runs import BRIEFS, latest, save, task_for
from agent.tools import Toolbox
from agent.ways_to_run import HELP, WAYS, CantRun, cost_line

HERE = Path(__file__).parent
FAILURES_IN_A_ROW = 3   # something is probably broken, so don't burn through the whole list


def gather(companies, folders: list[Path]) -> int:
    """Put the newest brief on each company into one file that's easy to send."""
    records = [json.loads(path.read_text(encoding="utf-8")) for path in map(latest, companies) if path]
    for folder in folders:
        folder.mkdir(exist_ok=True)
        text = json.dumps({"briefs": records}, indent=1, ensure_ascii=False)
        (folder / "all-briefs.txt").write_text(text, encoding="utf-8")
    return len(records)


def main() -> int:
    sys.stdout.reconfigure(errors="replace")  # some Windows terminals can't print every character
    parser = argparse.ArgumentParser(description="Research every company in a list.")
    parser.add_argument("--list", type=Path, default=HERE / "companies.csv")
    parser.add_argument("--max", type=int, help="stop after this many companies")
    parser.add_argument("--again", action="store_true", help="redo companies that already have a brief")
    parser.add_argument("--copy-to", type=Path, help="also put all-briefs.txt in this folder")
    parser.add_argument("--with", dest="way", choices=WAYS, default="plan", help=HELP)
    options = parser.parse_args()
    try:
        companies = read_list(options.list)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    if options.copy_to and not options.copy_to.is_dir():
        parser.error(f"there's no folder called {options.copy_to}")

    folders = [BRIEFS] + ([options.copy_to] if options.copy_to else [])
    todo = [c for c in companies if options.again or not latest(c)][:options.max]
    print(f"{len(companies)} companies in the list, {len(todo)} to do now. Press Ctrl+C to stop at any time.")
    cost, failed, in_a_row, stopped = 0.0, [], 0, ""

    for number, company in enumerate(todo, 1):
        print(f"\n===== {number} of {len(todo)}: {company.name or company.code} ({company}) =====")
        toolbox = Toolbox(HERE / "inbox")
        try:
            result = WAYS[options.way](task_for(company), toolbox)
        except CantRun as problem:
            stopped = str(problem)
            break
        except KeyboardInterrupt:
            stopped = "You stopped it."
            break
        cost += result.cost
        path = save(company, result, options.way)
        print(f"Stopped because {result.stopped_because}. {result.steps} steps, {toolbox.rejections} rejected drafts.")
        if result.brief:
            in_a_row = 0
            gather(companies, folders)
        if result.hit_limit:
            stopped = "Your Claude plan's usage limit is reached, so I've stopped."
            if result.limit_resets_at:
                resets = datetime.fromtimestamp(result.limit_resets_at)
                stopped += f" It resets at {resets:%H:%M on %d %B} by this computer's clock."
            break
        if not result.brief:
            print(f"No brief for this one. Its steps are in briefs/{path.name}")
            failed.append(company)
            in_a_row += 1
            if in_a_row == FAILURES_IN_A_ROW:
                stopped = f"{in_a_row} companies in a row didn't work, so I've stopped."
                break

    ready = gather(companies, folders)
    print("\n" + "=" * 60)
    if stopped:
        print(stopped)
    if failed:
        print("No brief for: " + ", ".join(str(c) for c in failed))
    print(f"{ready} of {len(companies)} companies have a brief. {cost_line(options.way, cost)}")
    if ready < len(companies):
        print("To carry on later, run the same command again.")
    print(f"To send them, use this one file: {folders[-1] / 'all-briefs.txt'}")
    return 0 if ready == len(companies) else 1


if __name__ == "__main__":
    sys.exit(main())
