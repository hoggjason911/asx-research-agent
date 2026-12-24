"""The rules a brief has to pass.

The instructions ask Claude to follow these rules. This file makes sure of it: a brief
that breaks one is sent back with the reason, and Claude has to fix it.
"""
import re
from datetime import date

from . import config
from .sources import Source, host_of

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
        number = number.lstrip("0")
        found.add("0" + number if number[:1] in ("", ".") else number)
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


MONTHS = ["jan(?:uary)?", "feb(?:ruary)?", "mar(?:ch)?", "apr(?:il)?", "may", "june?", "july?", "aug(?:ust)?",
          "sep(?:t(?:ember)?)?", "oct(?:ober)?", "nov(?:ember)?", "dec(?:ember)?"]


def read_date(text: str) -> date | None:
    """'2026-09-24' or '2026-09' as a date. A month on its own counts from its first day."""
    try:
        return date.fromisoformat(text if len(text) > 7 else text + "-01")
    except ValueError:
        return None


def date_is_in(text: str, source: Source) -> bool:
    """Is this date written on the page, or in its address? Sites write dates many ways."""
    day, page = read_date(text), normalise(f"{source.location} {source.text}")
    if day is None:
        return False
    month = rf"{MONTHS[day.month - 1]}\.?"
    numbers = rf"\b{day.year}[-/.]?{day.month:02}"
    if len(text) <= 7:
        return bool(re.search(rf"\b{month}\b|{numbers}", page))
    d, m, y = rf"0?{day.day}", rf"0?{day.month}", rf"(?:{day.year}|{day.year % 100:02})"
    ways = [rf"\b{d}(?:st|nd|rd|th)?[\s-]+(?:of\s+)?{month}(?![a-z])", rf"\b{month}\s+{d}(?:st|nd|rd|th)?\b",
            rf"{numbers}[-/.]?{day.day:02}(?!\d)", rf"\b{day.year}[-/]{m}[-/]{d}\b",
            rf"\b{d}[-/.]{m}[-/.]{y}\b", rf"\b{m}[-/.]{d}[-/.]{y}\b"]
    return any(re.search(way, page) for way in ways)


def headline_link(quote: str, source: Source) -> str | None:
    """If the quote is only the words of a link, return where the link goes."""
    quote = normalise(quote)
    for words, target in source.links.items():
        words = normalise(words)
        if len(words) >= 15 and (quote in words or (words in quote and len(words) >= 0.6 * len(quote))):
            return target
    return None


def website(host: str) -> str:
    """'investors.csl.com' gives 'csl.com', and 'www.abc.net.au' gives 'abc.net.au'."""
    parts = host.split(".")
    short_ending = len(parts) > 2 and len(parts[-1]) == 2 and len(parts[-2]) <= 3
    return ".".join(parts[-3 if short_ending else -2:])


def is_official(source: Source, company_website: str) -> bool:
    """The company's own words, a government site, or a file the user saved."""
    if not source.location.startswith(("http://", "https://")):
        return True
    host = host_of(source.location)
    own = host_of(company_website if "//" in company_website else "//" + company_website)
    return (bool(own) and website(host) == website(own)
            or website(host) in config.RELEASE_SITES
            or bool(re.search(r"(?:^|\.)(?:gov|govt|go|gouv|admin)(?:\.[a-z]{2})?$", host)))


def backing(fact: dict, sources: dict[str, Source], company_website: str = "") -> str:
    """How well supported a fact is: 'official', 'two sources' or 'one source'."""
    used = [sources[i] for i in (fact["source_id"], fact.get("second_source_id")) if i]
    if any(is_official(source, company_website) for source in used):
        return "official"
    return "two sources" if len(used) == 2 else "one source"


def _second_source_problem(fact: dict, sources: dict[str, Source]) -> str | None:
    second = sources.get(fact["second_source_id"])
    if second is None:
        return f"{fact['second_source_id']!r} isn't a source you opened in this run."
    if website(host_of(second.location)) == website(host_of(sources[fact["source_id"]].location)):
        return "the second source has to be a different website."
    quote = fact.get("second_quote", "")
    if len(normalise(quote)) < 15 or normalise(quote) not in normalise(second.text):
        return f"the second quote isn't in {second.id}. Copy it word for word."
    if numbers_in(fact["text"]) - numbers_in(quote):
        return "the second quote doesn't have all the fact's numbers, so it doesn't confirm them."
    if headline_link(quote, second):
        return "the second quote is only the headline of another page."
    return None


def problems_with(brief: dict, sources: dict[str, Source], today: date | None = None) -> list[str]:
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
        else:
            link = headline_link(quote, source)
            if link:
                problems.append(f"Fact {n}: the quote is only the headline of another page. Open that page and quote "
                                f"what it says: {link}")
        when = fact.get("date", "")
        if when and read_date(when) is None:
            problems.append(f"Fact {n}: write the date as YYYY-MM-DD, or YYYY-MM if there's no day.")
        elif when and read_date(when) > (today or date.today()):
            problems.append(f"Fact {n}: the date is when this happened or was published, so it can't be in the future.")
        elif when and not date_is_in(when, source):
            problems.append(f"Fact {n}: {when} isn't on that page. Use a date the page gives, or leave it empty.")
        if fact.get("second_source_id"):
            problem = _second_source_problem(fact, sources)
            if problem:
                problems.append(f"Fact {n}: {problem} Fix it, or leave the second source empty.")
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
