"""See the loop work for free, with no API key:  python demo.py

The company is made up, and Claude's side is a script (see agent/scripted.py). The loop, the tools
and the checks are the real ones. Watch the first draft get rejected.
"""
import sys
from datetime import date
from pathlib import Path

from agent.brief import to_markdown
from agent.loop import run_agent
from agent.scripted import ScriptedClient, picks, says
from agent.tools import Toolbox

RESULTS = "2026-08-20-full-year-results.txt"


def fact(topic, text, quote):
    return {"topic": topic, "text": text, "date": "2026-08-20", "source_id": "S1", "quote": quote,
            "second_source_id": "", "second_quote": ""}


REVENUE = fact("results", "Revenue rose 12% to $84.2 million.",
               "Revenue was $84.2 million, up 12% on the previous year.")
# The first draft works out "18%" by itself. No source says that, so the checks refuse it.
PROFIT_DRAFT = fact("results", "Net profit fell 18% to $6.1 million.",
                    "Net profit after tax was $6.1 million, down from $7.4 million the previous year.")
PROFIT_FIXED = {**PROFIT_DRAFT, "text": "Net profit after tax fell from $7.4 million to $6.1 million."}
DIVIDEND = fact("money raised or returned", "The final dividend is 3.0 cents per share, fully franked.",
                "The Board declared a fully franked final dividend of 3.0 cents per share")
CHAIR = fact("people", "Chair Priya Raman is retiring in November 2026.",
             "Chair Priya Raman will retire at the end of the Annual General Meeting in November 2026.")
QUESTIONS = ["How much of the higher freight and packaging cost does the company expect to continue?"]


def script() -> ScriptedClient:
    company = "Quokka Lane Foods Limited (made up)"
    return ScriptedClient(
        says(picks("list_saved_files")),
        says(picks("read_saved_file", name=RESULTS, part=1)),
        says(picks("submit_brief", company=company, facts=[REVENUE, PROFIT_DRAFT, DIVIDEND, CHAIR],
                   open_questions=QUESTIONS)),
        says(picks("submit_brief", company=company, facts=[REVENUE, PROFIT_FIXED, DIVIDEND, CHAIR],
                   open_questions=QUESTIONS)),
    )


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")  # some Windows terminals can't print every character
    print("SCRIPTED DEMO: a made-up company, and no real AI involved.\n")
    toolbox = Toolbox(Path(__file__).parent / "evals" / "fixtures" / "results", use_web=False)
    result = run_agent(script(), "Company: ASX code ZZQ", toolbox)
    print(f"\nStopped because {result.stopped_because}.\n")
    print(to_markdown("ASX: ZZQ", result.brief, toolbox.sources, today=date(2026, 12, 1)))
