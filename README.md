# ASX research agent

An AI agent that researches a listed company and writes a short brief. It was built for the Australian Securities Exchange (ASX), and it can cover companies on 14 other exchanges too. Every line has a source and the exact words that prove it. It never says buy, sell or hold.

> General information only, not financial advice. AI makes mistakes, so check anything you plan to rely on.

## What makes it an agent

A chatbot answers in one go. This one is given a goal and some tools, and Claude decides what to do next: which file to open, what to search for, when it has enough. The code runs each choice, shows Claude the result and asks again.

```mermaid
flowchart TD
    A[You give it a company code] --> B{Claude picks the next step}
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

That loop is about 60 lines, in [`agent/loop.py`](agent/loop.py). When you run it on a Claude plan, Claude Code does the looping instead, with the same tools and checks.

## The part worth stealing: it can't mark its own homework

Telling an AI "don't make things up" isn't enough. So when Claude hands in a brief, ordinary Python in [`agent/checks.py`](agent/checks.py) checks it:

| Check | What it stops |
|---|---|
| The quote appears word for word in a source opened in this run | Made-up quotes and sources |
| Every number in the fact is also in its quote | Wrong figures, and sums nobody published |
| A fact that names a currency has a quote that names it too | Guessing whether "$" is Australian or US |
| The date it gives is on the page | Old news passed off as new |
| The quote isn't just a headline linking to another page | Facts from stories it never opened |
| Statements need a source, and anything else must be a question | Guesses dressed up as facts |
| No wording that sounds like advice | "Strong buy", "looks cheap" |

A fact that doesn't come from the company, a release site or a government needs a second source on a different website. If the agent can't find one, the brief says "Only one source" next to that fact.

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

## See a real one

[**The first real run, on BHP**](examples/first-real-run-bhp.md) shows what the agent wrote, whether it was right, and what the run showed was broken. It took 14 steps, and the checks sent one draft back.

Then it ran on 15 companies. Of the 121 facts it wrote, 118 held up when they were checked afterwards, with Claude's help, against company documents or a second report. The other three taught it the most:

| What went wrong | What changed |
|---|---|
| It repeated an article's date for Woodside's job cuts. Woodside had confirmed the cuts but gave no date | One news article isn't enough now. The company's own presentation was also too big to open, so the size limit went up |
| It said McDonald's was discussing a new menu. The story was three months old, and the menu was already being tested | Every fact shows its date, and the agent has to look for newer news. A warning on old facts is the next piece to build |
| A Telstra buy-back total came from one automated report, and nothing else confirmed it | It has to find a second source, or say there's only one |

Some facts also came from headlines on a list of news, so now it has to open the story.

## Run it for real

### Setup

Claude has to do the thinking, so you need one of these. Both get the same tools, instructions and checks.

| | Your own Claude plan (the default) | The API |
|---|---|---|
| Who it suits | Running it yourself | Building something other people will use |
| What you need | Pro, Max or another plan that includes Claude Code | A [Claude Console](https://platform.claude.com) account with credit |
| What a run costs | Part of your plan's usage limits | Billed per run |
| How to pick it | Nothing to add | `--with api` |

**With your plan.** Install one more package, then sign in once. It opens your browser.

Mac, Linux or Ubuntu on Windows:

```bash
.venv/bin/python -m pip install -r requirements-plan.txt
.venv/lib/python3*/site-packages/claude_agent_sdk/_bundled/claude auth login
```

Windows (PowerShell):

```powershell
.venv\Scripts\python -m pip install -r requirements-plan.txt
.venv\Lib\site-packages\claude_agent_sdk\_bundled\claude.exe auth login
```

The package is large (about 160 MB to download) because it includes Claude Code. If you already use Claude Code on this computer, you may be signed in already. The agent ignores any API key on this route, so it can't bill one by accident.

This is for your own runs. Everyone who tries the project signs in with their own account, and [Anthropic asks](https://code.claude.com/docs/en/legal-and-compliance) anyone building a product for others to use API keys.

**With the API.** Sign in once, then add `--with api` to any command:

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
.venv\Scripts\python research.py BHP --with api
.venv\Scripts\python research.py NASDAQ:AAPL
```

A code on its own means the ASX. Anywhere else, put the exchange first, because the same code can mean different companies in different places. The exchanges it knows are in [`agent/company.py`](agent/company.py), and you can add more.

To give it documents to read first, save them in `inbox/`. Briefs are saved in `briefs/`, each with a list of the steps it took. Git ignores both folders.

### Run a whole list

```powershell
.venv\Scripts\python run_list.py
.venv\Scripts\python run_list.py --max 3
```

This works through [`companies.csv`](companies.csv), which you can edit. It starts with 15 well-known names: eight on the ASX and seven from overseas, in turn, so a run that's cut short still gives you a mix.

- **Stop and start:** each brief is saved when it's done. Run the same command again and it carries on with the ones that are left. `--again` starts over.
- **Plan limits:** when your Claude plan runs out, it stops and says when the limit resets. The company it was on is started again next time.
- **One file to share:** every brief also goes into `briefs/all-briefs.txt`, as JSON. Add `--copy-to` and a folder to get a copy there.

### Cost

**With your plan:** nothing extra. Runs share your plan's [usage limits](https://support.claude.com/en/articles/11145838) with the Claude app. If you've turned on usage credits, Claude can carry on past a limit and charge you for it. The agent stops when it sees that happen, but a step or two could still be charged. To rule that out, turn usage credits off in Claude's settings, under Usage.

**With the API** (checked 24 December 2026, in US dollars):

- **Claude:** the model in `config.py` costs $2 per million tokens read and $10 per million written. [Current prices](https://platform.claude.com/docs/en/about-claude/pricing)
- **Web search:** $10 per 1,000 searches.

**The brakes** work on both: at most 20 steps and 8 searches, and no new step once a run's estimate at API prices passes $1.25. The first 15 runs averaged $0.53. A step already under way can go a little over.

Each run prints its estimate at the end.

## Is it any good?

There are two kinds of test.

**Tests of the code** are free and need no account. If you've installed `requirements-plan.txt`, they also run the real Claude Code against a pretend Claude on your computer:

```powershell
.venv\Scripts\python -m unittest discover -s tests
```

**Tests of the agent** (called evals) ask it six questions about a made-up company where the right answer is known. They use your plan's limits, or cost money with `--with api`:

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

### What's been tested so far

| | With real Claude | With a pretend Claude |
|---|---|---|
| Claude plan | 16 runs on 15 companies, on Ubuntu under Windows, 24 December 2026 | Yes |
| API | Not yet | Yes |
| The six evals | Not yet | The scorer only |
| The list and overseas companies | Yes, all 15 | Yes |
| Changes made after those runs | Not yet | Yes |
| Plain Windows and Mac commands | Not yet | Not yet |

## Where it gets its facts

- **It never opens the ASX website.** [ASX's terms](https://www.asx.com.au/legals/terms-of-use) don't allow robots, scrapers or similar software. Companies usually post the same announcements on their own investor pages. You can also save one into `inbox/` yourself for your own use.
- **It stays off other big exchanges' websites too**, such as Nasdaq's and London's, because their terms haven't been checked.
- **Some company sites turn it away**, BHP's and Nestlé's among them. It stays out, and looks for the same release somewhere else.
- **US filings are optional.** Many big companies file with the US regulator, whose site [only lets programs in](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data) if they give a contact email. To use it, set `SEC_CONTACT` to your email before a run. It goes to sec.gov and nowhere else. This hasn't been tried on the real site yet.
- **It has no share prices.** Yahoo Finance is the usual free source, but the popular [yfinance](https://pypi.org/project/yfinance/0.2.39) library says that data is for personal use only.
- **It skips forums**, because posts there are opinion.
- **It asks first.** Before it opens a page, it checks the site's `robots.txt`, where sites say what automated tools may read.
- **It can only open pages its own search found**, so a web page can't send it somewhere else.

You can change the blocked list in [`agent/config.py`](agent/config.py). A site's terms still apply to you, whatever `robots.txt` says.

## What's where

```text
research.py          Run the agent on a company
run_list.py          Run it on every company in a list
companies.csv        The list
demo.py              Free scripted demo
agent/loop.py        The agent loop and its instructions (API)
agent/plan_loop.py   The same agent run by Claude Code (Claude plan)
agent/ways_to_run.py Picks between the two
agent/tools.py       The tools Claude can pick
agent/checks.py      The rules a brief has to pass
agent/sources.py     Reads web pages, PDFs and saved files
agent/company.py     Company codes and exchanges
agent/runs.py        Saves each run
agent/brief.py       Writes the Markdown page
agent/config.py      Model, spending limit and blocked sites
agent/scripted.py    The stand-in for Claude in the demo and tests
examples/            A scripted sample and a real run
agent/your_turn.py   Features still to build, with tests waiting
evals/               Six test questions and the scorer
tests/               Tests of the code
```

## Next

- [ ] A warning on facts that are getting old
- [ ] Share price change over a period, from a file you export yourself
- [ ] Show only what's new since the last brief
- [ ] A second agent that checks whether each quote really proves its fact

---

The first version was written with Claude.
