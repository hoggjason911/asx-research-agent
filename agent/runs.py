"""Running the agent on one company and keeping what it wrote."""
import json
from datetime import date, datetime
from pathlib import Path

from . import config
from .brief import to_markdown
from .checks import backing
from .company import Company
from .loop import Result

BRIEFS = Path(__file__).parent.parent / "briefs"
QUESTION = "What are the main things that have happened at this company in the last six months?"


def task_for(company: Company, question: str | None = None) -> str:
    return f"{company.described()}\nToday's date: {date.today().isoformat()}\nFocus: {question or QUESTION}"


def save(company: Company, result: Result, way: str, question: str | None = None, folder: Path = BRIEFS) -> Path:
    """Save the steps, and the brief if there is one. Returns the file to look at first."""
    folder.mkdir(exist_ok=True)
    now = datetime.now().astimezone()
    stem = f"{company.filename}-{now:%Y-%m-%d-%H%M}"
    # The steps show what it tried and which pages turned it away, so keep them either way.
    steps = folder / f"{stem}-steps.txt"
    steps.write_text("\n".join([*result.trace, f"Stopped because {result.stopped_because}."]) + "\n", encoding="utf-8")
    if not result.brief:
        return steps

    facts = [{**fact, "backing": backing(fact, result.toolbox.sources, result.brief.get("company_website", ""))}
             for fact in result.brief["facts"]]
    used = {source_id for fact in facts for source_id in (fact["source_id"], fact.get("second_source_id"))}
    record = {
        "exchange": company.exchange, "code": company.code, "name": company.name or result.brief["company"],
        "written": now.isoformat(timespec="minutes"), "question": question or QUESTION,
        "facts": facts, "open_questions": result.brief["open_questions"],
        "sources": {s.id: {"title": s.title, "location": s.location}
                    for s in result.toolbox.sources.values() if s.id in used},
        "run": {"model": config.MODEL, "effort": config.EFFORT, "way": way, "steps": result.steps,
                "rejected_drafts": result.toolbox.rejections, "cost_at_api_prices_usd": round(result.cost, 3),
                "trace": result.trace},
    }
    (folder / f"{stem}.json").write_text(json.dumps(record, indent=1, ensure_ascii=False), encoding="utf-8")
    page = folder / f"{stem}.md"
    page.write_text(to_markdown(str(company), result.brief, result.toolbox.sources), encoding="utf-8")
    return page


def latest(company: Company, folder: Path = BRIEFS) -> Path | None:
    """The newest saved brief on this company that answers the usual question."""
    for path in sorted(folder.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        record = json.loads(path.read_text(encoding="utf-8"))
        if (record["exchange"], record["code"], record["question"]) == (company.exchange, company.code, QUESTION):
            return path
    return None
