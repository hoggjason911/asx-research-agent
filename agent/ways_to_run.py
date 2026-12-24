"""Two ways to pay for Claude's thinking: your own Claude plan, or the API. Pick one with --with."""
from . import config
from .loop import Result, run_agent
from .tools import Toolbox

HELP = "plan uses your own Claude subscription, api uses an API key and is billed separately"


class CantRun(Exception):
    """Something needs fixing before Claude can work. The message says what."""


def with_plan(task: str, toolbox: Toolbox, say=print) -> Result:
    try:
        from .plan_loop import claude_code, on_a_plan, run_on_plan
    except ImportError as error:
        raise CantRun("One more install is needed to use your Claude plan:\n"
                      "  python -m pip install -r requirements-plan.txt") from error
    if not on_a_plan():
        raise CantRun("Sign in with your Claude account first, then run this again:\n"
                      f'  "{claude_code()}" auth login')
    return run_on_plan(task, toolbox, say)


def with_api(task: str, toolbox: Toolbox, say=print) -> Result:
    import anthropic

    try:
        return run_agent(anthropic.Anthropic(), task, toolbox, say)
    except anthropic.AuthenticationError as error:
        raise CantRun("Claude didn't accept your API key. See Setup in the README.") from error
    except anthropic.RateLimitError as error:
        raise CantRun("Too many requests just now. Wait a minute and try again.") from error
    except anthropic.APIStatusError as error:
        raise CantRun(f"Claude's API answered with an error: {error.message}") from error
    except anthropic.APIConnectionError as error:
        raise CantRun("Couldn't reach Claude's API. Check your internet connection.") from error
    except (anthropic.AnthropicError, TypeError) as error:
        # The SDK raises one of these before sending anything if it finds no credentials.
        raise CantRun(f"Couldn't start: {error}\nSee Setup in the README.") from error


WAYS = {"plan": with_plan, "api": with_api}


def cost_line(way: str, cost: float) -> str:
    if way == "plan":
        return f"It used your Claude plan's limits. Through the API it would cost about US${cost:.3f}."
    return f"Cost about US${cost:.3f} at the prices in config.py for {config.MODEL}."
