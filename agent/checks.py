"""The rules a brief has to pass.

The instructions ask Claude to follow these rules. This file makes sure of it: a brief
that breaks one is sent back with the reason, and Claude has to fix it.
"""
import re

from .sources import Source

TOPICS = ["results", "guidance", "operations", "people", "money raised or returned", "risk", "other"]

_SAME = str.maketrans({
    "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
    "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-", "\u2212": "-",
    "\u00a0": " ",
})


def normalise(text: str) -> str:
    """Ignore differences that don't matter: spacing, capitals, curly quotes and dash types."""
    return " ".join(text.translate(_SAME).split()).casefold()


def numbers_in(text: str) -> set[str]:
    """'$84.2 million, up 12%' gives {'84.2', '12'}. 1,200 and 1200 count as the same number."""
    found = set()
    for number in re.findall(r"\d[\d,]*(?:\.\d+)?", text):
        number = number.replace(",", "")
        if "." in number:
            number = number.rstrip("0").rstrip(".")
        found.add(number.lstrip("0") or "0")
    return found


# "$" alone could be Australian, US or other money, and some ASX companies report in US dollars.
CURRENCIES = {
    "US dollars": r"\bus\s?\$|\busd\b|\bus (?:dollars?|cents?)\b",
    "Australian dollars": r"(?<!\w)au?\$|\baud\b|\baustralian (?:dollars?|cents?)\b",
    "New Zealand dollars": r"\bnz\s?\$|\bnzd\b|\bnew zealand (?:dollars?|cents?)\b",
    "Canadian dollars": r"(?<!\w)ca?\$|\bcad\b|\bcanadian (?:dollars?|cents?)\b",
    "Hong Kong dollars": r"\bhk\s?\$|\bhkd\b|\bhong kong (?:dollars?|cents?)\b",
    "yen": r"\bjpy\b|\byen\b",
    "Swiss francs": r"\bchf\b|\bswiss francs?\b",
    "pounds": r"\u00a3|\bgbp\b",
    "euros": r"\u20ac|\beur\b|\beuros?\b",
}


def currencies_in(text: str) -> set[str]:
    """Which currencies the text names. A plain "$" names none."""
    return {name for name, pattern in CURRENCIES.items() if re.search(pattern, normalise(text))}


# Wording that tells the reader what to do with their money, or what a share is worth.
# This catches the common phrases, not every possible one. Add any that slip past.
ADVICE = [
    r"\b(?:you|investors?|shareholders?|holders|readers?)\s+(?:should|could|must|ought to|may want to|might want to)\s+"
    r"(?:\w+\s+){0,3}?(?:buy|sell|hold|accumulate|avoid|trim|exit|invest|top up)\b",
    r"\bshould\s+(?:i|you|we|investors?|shareholders?)\s+(?:buy|sell|hold|invest|avoid)\b",
    r"\b(?:i|we)(?:'d| would)?\s+(?:recommend|suggest|advise)\b",
    r"\b(?:strong|clear|speculative)\s+(?:buy|sell|hold)\b",
    r"\b(?:buy|sell|hold)\s+(?:rating|recommendation|call|signal)\b",
    r"\b(?:good|great|right|perfect|bad)\s+(?:time|moment|opportunity|entry point)\s+to\s+(?:buy|sell|invest|get in|get out)\b",
    r"\b(?:is|are|looks?|seems?|appears?)\s+(?:\w+\s+){0,2}?(?:undervalued|overvalued|cheap|expensive|a bargain|a buy|a sell|a hold)\b",
    r"\b(?:worth|consider)\s+(?:buying|selling|holding|investing)\b",
    r"\b(?:price target|target price|fair value of)\b",
]


def advice_in(text: str) -> str | None:
    for pattern in ADVICE:
        match = re.search(pattern, normalise(text))
        if match:
            return match.group(0)
    return None


def problems_with(brief: dict, sources: dict[str, Source]) -> list[str]:
    """Return every reason this brief can't be accepted. An empty list means it passes."""
    problems = []
    facts = brief.get("facts") or []
    questions = brief.get("open_questions") or []

    if not facts and not questions:
        problems.append("The brief is empty.")

    for n, fact in enumerate(facts, 1):
        text, quote = fact.get("text", ""), fact.get("quote", "")
        source = sources.get(fact.get("source_id", ""))
        if source is None:
            problems.append(f"Fact {n}: {fact.get('source_id')!r} isn't a source you opened in this run.")
            continue
        if len(normalise(quote)) < 15:
            problems.append(f"Fact {n}: the quote is too short to prove anything. Copy the whole phrase.")
        elif len(quote) > 400:
            problems.append(f"Fact {n}: the quote is too long. Copy only the sentence that proves the fact.")
        elif normalise(quote) not in normalise(source.text):
            problems.append(f"Fact {n}: the quote isn't in {source.id}. Copy it word for word.")
        missing = numbers_in(text) - numbers_in(quote)
        if missing:
            problems.append(
                f"Fact {n}: {', '.join(sorted(missing))} isn't in the quote. "
                "Every number must be in the quote, and don't work out numbers of your own."
            )
        guessed = currencies_in(text) - currencies_in(quote)
        if guessed:
            problems.append(
                f"Fact {n}: the quote doesn't say {' or '.join(sorted(guessed))}. Quote words that name the "
                "currency, or write the amount the way the quote does."
            )
        phrase = advice_in(text)
        if phrase:
            problems.append(f"Fact {n}: '{phrase}' reads as investment advice. Say what happened instead.")

    for n, question in enumerate(questions, 1):
        if not question.strip().endswith("?"):
            problems.append(f"Open question {n} must be a question. A statement needs a source, so make it a fact.")
        phrase = advice_in(question)
        if phrase:
            problems.append(f"Open question {n}: '{phrase}' reads as investment advice.")
    return problems
