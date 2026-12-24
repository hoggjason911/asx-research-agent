"""Turning an accepted brief into a Markdown page."""
import re
from datetime import date

from .sources import Source

FOOTER = (
    "*Written by an AI agent from the sources above. Each quote was checked against its source, "
    "but check anything you plan to rely on. General information only, not financial advice.*"
)


def _source_line(source: Source) -> str:
    title = source.title.replace("[", "(").replace("]", ")")
    if source.location.startswith(("http://", "https://")):
        return f"[{title}](<{source.location}>)"
    return f"{title} (saved file)" if title == source.location else f"{title} (saved file: {source.location})"


def to_markdown(company: str, brief: dict, sources: dict[str, Source], today: date | None = None) -> str:
    used = list(dict.fromkeys(f["source_id"] for f in brief["facts"]))
    number = {source_id: n for n, source_id in enumerate(used, 1)}

    # Claude sometimes puts the code in the name as well, so take it off. company looks like "ASX: BHP".
    code = re.escape(company.split(": ")[-1])
    name = re.sub(rf"\s*\((?:\w+:\s*)?{code}\)\s*$", "", brief["company"], flags=re.IGNORECASE)
    lines = [f"# {name} ({company})", "", f"Brief written {(today or date.today()).isoformat()}", ""]
    lines += ["## What the sources say", ""]
    lines += [f"- **{f['topic'].capitalize()}:** {f['text']} [{number[f['source_id']]}]" for f in brief["facts"]]
    if not brief["facts"]:
        lines.append("Nothing that could be backed by a source.")
    if brief["open_questions"]:
        lines += ["", "## Still open", ""] + [f"- {q}" for q in brief["open_questions"]]
    if used:
        lines += ["", "## Sources", ""]
        for source_id in used:
            lines.append(f"{number[source_id]}. {_source_line(sources[source_id])}")
            for fact in brief["facts"]:
                if fact["source_id"] == source_id:
                    lines.append(f"   - \u201c{' '.join(fact['quote'].split())}\u201d")
    return "\n".join([*lines, "", FOOTER, ""])
