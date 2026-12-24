"""Research one ASX company.

    python research.py BHP
    python research.py BHP --question "What changed in the latest production report?"
    python research.py BHP --files-only
"""
import argparse
import re
import sys
from datetime import date, datetime
from pathlib import Path

import anthropic

from agent import config
from agent.brief import to_markdown
from agent.loop import run_agent
from agent.tools import Toolbox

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
    options = parser.parse_args()

    ticker = options.ticker.upper().removesuffix(".AX")
    if not re.fullmatch(r"[A-Z0-9]{3,6}", ticker):
        parser.error("an ASX code is 3 to 6 letters or numbers")

    toolbox = Toolbox(HERE / "inbox", use_web=not options.files_only)
    try:
        result = run_agent(anthropic.Anthropic(), task_for(ticker, options.question), toolbox)
    except anthropic.AuthenticationError:
        print("Claude didn't accept your sign-in or API key. See Setup in the README.")
        return 1
    except anthropic.RateLimitError:
        print("Too many requests just now. Wait a minute and try again.")
        return 1
    except anthropic.APIStatusError as error:
        print(f"Claude's API answered with an error: {error.message}")
        return 1
    except anthropic.APIConnectionError:
        print("Couldn't reach Claude's API. Check your internet connection.")
        return 1
    except (anthropic.AnthropicError, TypeError) as error:
        # The SDK raises one of these before sending anything if it finds no credentials.
        print(f"Couldn't start: {error}\nSee Setup in the README.")
        return 1

    print(f"\nStopped because {result.stopped_because}.")
    print(f"{result.steps} steps, {toolbox.rejections} rejected drafts, about US${result.cost:.3f} "
          f"at the prices in config.py for {config.MODEL}.")
    if not result.brief:
        return 1

    folder = HERE / "briefs"
    folder.mkdir(exist_ok=True)
    path = folder / f"{ticker}-{datetime.now():%Y-%m-%d-%H%M}.md"
    path.write_text(to_markdown(ticker, result.brief, toolbox.sources), encoding="utf-8")
    print(f"Saved to {path.relative_to(HERE)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
