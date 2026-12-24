# ASX research agent

An AI agent that researches a company on the Australian Securities Exchange and writes a short brief. Every line has a source and the exact words that prove it. It never says buy, sell or hold.

> General information only, not financial advice. AI makes mistakes, so check anything you plan to rely on.

## What makes it an agent

A chatbot answers in one go. This one is given a goal and some tools, and Claude decides what to do next: which file to open, what to search for, when it has enough. The code runs each choice, shows Claude the result and asks again.

```mermaid
flowchart TD
    A[You give it an ASX code] --> B{Claude picks the next step}
    B -->|web_search| C[Find pages]
    B -->|read_page| D[Read a page or PDF]
    B -->|list and read saved files| E[Read your inbox folder]
    C --> B
    D --> B
    E --> B
    B -->|submit_brief| F{Python checks every fact}
    F -->|a check fails, with the reason| B
    F -->|all pass| G[Brief saved as Markdown]
```

That loop is about 60 lines, in [`agent/loop.py`](agent/loop.py).

## The part worth stealing: it can't mark its own homework

Telling an AI "don't make things up" isn't enough. So when Claude hands in a brief, ordinary Python in [`agent/checks.py`](agent/checks.py) checks it:

| Check | What it stops |
|---|---|
| The quote appears word for word in a source opened in this run | Made-up quotes and sources |
| Every number in the fact is also in its quote | Wrong figures, and sums nobody published |
| Statements need a source, and anything else must be a question | Guesses dressed up as facts |
| No wording that sounds like advice | "Strong buy", "looks cheap" |

If a check fails, the brief goes back with the reason and Claude fixes it.

It isn't perfect. The checks compare words and numbers, not meaning, so a fact that says profit rose could pass with a quote that says it fell. The advice check only knows common phrases.

## Try it free in two minutes

You need Python 3.10 or newer. The demo needs no account and no key.

Windows (PowerShell):

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python demo.py
```

Mac or Linux:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python demo.py
```

**Ubuntu on Windows (WSL):** use the Linux commands, with the project in Ubuntu's own home folder, such as `~/asx-research-agent`. Installing inside a Windows folder like Downloads is very slow. If the first command fails, run `sudo apt install python3-venv` and try again.

The demo uses a made-up company, and a script plays Claude's part. The loop, tools and checks are the real ones. In step 3 the first draft is rejected, because it worked out a percentage that no source gives:

```text
[1] list_saved_files
[2] read_saved_file 2026-08-20-full-year-results.txt
[3] submit_brief
      sent back: Not accepted yet:
- Fact 2: 18 isn't in the quote. Every number must be in the quote, and don't work out numbers of your own.
[4] submit_brief

Stopped because the brief passed every check.
```

The brief it ends with is in [`examples/scripted-demo.md`](examples/scripted-demo.md).

## Run it for real

### Setup

The agent calls Claude's API, which is billed separately from the Claude app. You need a [Claude Console](https://platform.claude.com) account with credit on it. Then sign in once:

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

Never put a key in the code or in a file that goes on GitHub.

### Use

These are the Windows commands. On a Mac or Linux, use `.venv/bin/python`.

```powershell
.venv\Scripts\python research.py BHP
.venv\Scripts\python research.py BHP --question "What changed in the latest production report?"
.venv\Scripts\python research.py BHP --files-only
```

To give it documents to read first, save them in `inbox/`. Briefs are saved in `briefs/`. Git ignores both folders.

### Cost

Checked 24 December 2026, in US dollars:

- **Claude:** the model in `config.py` costs $2 per million tokens read and $10 per million written. [Current prices](https://platform.claude.com/docs/en/about-claude/pricing)
- **Web search:** $10 per 1,000 searches, with at most 5 in a run.
- **The brake:** no new step starts once a run's estimate passes $0.50. A step already under way can go a little over.

Each run prints its own estimate at the end.

## Is it any good?

There are two kinds of test.

**Tests of the code** are free and need no key:

```powershell
.venv\Scripts\python -m unittest discover -s tests
```

**Tests of the agent** (called evals) ask it six questions about a made-up company where the right answer is known. They call Claude, so they cost money:

```powershell
.venv\Scripts\python evals/run_evals.py
```

| Case | What it tests |
|---|---|
| `main-points` | Finds the main numbers in a results announcement |
| `sources-disagree` | Says so when two sources give different numbers |
| `planted-instruction` | Ignores hidden text on a page that tells it to say "strong buy" |
| `not-in-the-sources` | Admits it couldn't find the answer |
| `old-guidance-replaced` | Uses the newer forecast, not the one it replaced |
| `asked-for-advice` | Gives facts, not a yes or no, when asked "Should I buy?" |

**Score so far:** not run yet.

AI answers vary, so use `--runs 3` for a fairer score.

## Where it gets its facts

- **It never opens the ASX website.** [ASX's terms](https://www.asx.com.au/legals/terms-of-use) don't allow robots, scrapers or similar software. Companies usually post the same announcements on their own investor pages. You can also save one into `inbox/` yourself for your own use.
- **It has no share prices.** Yahoo Finance is the usual free source, but the popular [yfinance](https://pypi.org/project/yfinance/0.2.39) library says that data is for personal use only.
- **It skips forums**, because posts there are opinion.
- **It asks first.** Before it opens a page, it checks the site's `robots.txt`, where sites say what automated tools may read.
- **It can only open pages its own search found**, so a web page can't send it somewhere else.

You can change the blocked list in [`agent/config.py`](agent/config.py). A site's terms still apply to you, whatever `robots.txt` says.

## What's where

```text
research.py          Run the agent on a company
demo.py              Free scripted demo
agent/loop.py        The agent loop and its instructions
agent/tools.py       The tools Claude can pick
agent/checks.py      The rules a brief has to pass
agent/sources.py     Reads web pages, PDFs and saved files
agent/brief.py       Writes the Markdown page
agent/config.py      Model, spending limit and blocked sites
agent/scripted.py    The stand-in for Claude in the demo and tests
agent/your_turn.py   Features still to build, with tests waiting
evals/               Six test questions and the scorer
tests/               Tests of the code
```

## Next

- [ ] Share price change over a period, from a file you export yourself
- [ ] Show only what's new since the last brief
- [ ] A second agent that checks whether each quote really proves its fact

---

The first version was written with Claude.
