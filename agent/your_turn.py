"""Three pieces still to build. They match the Next list in the README.

Each has tests waiting in tests/test_your_turn.py. They're skipped while a function still raises
NotImplementedError, and start running as soon as you replace that line.
"""


def price_change(csv_text: str, start: str, end: str) -> dict:
    """Piece 1. Work out how a share price moved between two dates.

    csv_text has a header row with Date (YYYY-MM-DD) and Close columns, in any date order.
    Use the last close on or before each date, because markets close on weekends and holidays.
    Return {"start_close": 2.0, "end_close": 2.5, "change_percent": 25.0}, with the percentage
    rounded to one decimal place. Raise ValueError if there's no price on or before a date.
    """
    raise NotImplementedError


def new_facts(previous: dict, current: dict) -> list[dict]:
    """Piece 2. Compare two briefs on the same company and return only the facts that are new.

    A fact is old if the previous brief has the same quote, ignoring spacing, capitals and curly
    quotes. (checks.normalise already handles that.)
    """
    raise NotImplementedError


def second_opinion(client, fact: dict) -> tuple[bool, str]:
    """Piece 3. Ask Claude, in a fresh conversation, whether a quote really proves a fact.

    The checks in checks.py only compare words and numbers. They'd accept "Profit rose to $6.1
    million" with the quote "Profit fell to $6.1 million". Show Claude the fact's text and its
    quote, and nothing else. Return (True or False, the reason in one sentence).

    Use client.beta.messages.create the way loop.py does, with one strict tool called "verdict"
    that takes "supported" (boolean) and "reason" (string).
    """
    raise NotImplementedError
