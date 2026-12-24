"""Turning an accepted brief into a Markdown page."""
import re
from datetime import date

from .checks import backing, read_date
from .sources import Source
from .your_turn import age_note

FOOTER = (
    "*Written by an AI agent from the sources above. Each quote was checked against its source, "
    "but check anything you plan to rely on. General information only, not financial advice.*"
)


def _source_line(source: Source) -> str:
    title = source.title.replace("[", "(").replace("]", ")")
    if source.location.startswith(("http://", "https://")):
        return f"[{title}](<{source.location}>)"
    return f"{title} (saved file)" if title == source.location else f"{title} (saved file: {source.location})"


def _fact_line(fact: dict, number: dict[str, int], sources: dict[str, Source], website: str, today: date) -> str:
    """One fact, with its date, where it came from and any warnings."""
    ids = [i for i in (fact["source_id"], fact.get("second_source_id")) if i]
    line = f"- **{fact['topic'].capitalize()}:** {fact['text']}"
    day = read_date(fact.get("date", ""))
    if day:
        line += f" ({day.day} {day:%B %Y})" if len(fact["date"]) > 7 else f" ({day:%B %Y})"
    line += " " + "".join(f"[{number[i]}]" for i in ids)
    notes = []
    if backing(fact, sources, website) == "one source":
        notes.append("Only one source, and it isn't the company.")
    try:
        notes.append(age_note(day, today))
    except NotImplementedError:
        pass    # it's a piece still to build, in your_turn.py
    return " ".join([line, *(f"*{note}*" for note in notes if note)])


def to_markdown(company: str, brief: dict, sources: dict[str, Source], today: date | None = None) -> str:
    today = today or date.today()
    used = list(dict.fromkeys(i for f in brief["facts"] for i in (f["source_id"], f.get("second_source_id")) if i))
    number = {source_id: n for n, source_id in enumerate(used, 1)}

    # Claude sometimes puts the code in the name as well, so take it off. company looks like "ASX: BHP".
    code = re.escape(company.split(": ")[-1])
    name = re.sub(rf"\s*\((?:\w+:\s*)?{code}\)\s*$", "", brief["company"], flags=re.IGNORECASE)
    lines = [f"# {name} ({company})", "", f"Brief written {today.isoformat()}", ""]
    lines += ["## What the sources say", ""]
    lines += [_fact_line(f, number, sources, brief.get("company_website", ""), today) for f in brief["facts"]]
    if not brief["facts"]:
        lines.append("Nothing that could be backed by a source.")
    if brief["open_questions"]:
        lines += ["", "## Still open", ""] + [f"- {q}" for q in brief["open_questions"]]
    if used:
        lines += ["", "## Sources", ""]
        for source_id in used:
            lines.append(f"{number[source_id]}. {_source_line(sources[source_id])}")
            for fact in brief["facts"]:
                for which, quote in (("source_id", "quote"), ("second_source_id", "second_quote")):
                    if fact.get(which) == source_id:
                        lines.append(f"   - \u201c{' '.join(fact[quote].split())}\u201d")
    return "\n".join([*lines, "", FOOTER, ""])
