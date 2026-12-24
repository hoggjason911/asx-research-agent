"""Every setting you might want to change lives here."""
import os

# Which Claude model does the thinking. Swap it here, or set CLAUDE_MODEL.
# Names and prices: https://platform.claude.com/docs/en/about-claude/pricing
MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-6")

# How hard the model works on each step: low, medium, high, xhigh or max.
EFFORT = "medium"

# US dollars per million tokens for MODEL (checked 24 December 2026).
# If you change MODEL, change these too, or the cost estimate will be wrong.
PRICE_INPUT = 2.00
PRICE_OUTPUT = 10.00
PRICE_CACHE_WRITE = 2.50
PRICE_CACHE_READ = 0.10
PRICE_PER_SEARCH = 10.00 / 1000

# Brakes. An agent runs in a loop, so it needs a reason to stop.
MAX_STEPS = 20          # calls to Claude in one run
MAX_COST_USD = 1.00     # no new step starts once the estimate passes this. A real run on BHP came to 0.41
MAX_SEARCHES = 5        # web searches in one run
MAX_TOKENS = 16000      # longest single reply

# Text is handed to Claude in parts this long (in characters).
PART_LENGTH = 20_000
MAX_DOWNLOAD_BYTES = 8_000_000

# Sites the agent never searches or opens.
BLOCKED_DOMAINS = [
    # ASX's terms bar robots, scrapers "or other similar software" from the site.
    # Save announcements into inbox/ yourself instead.
    # https://www.asx.com.au/legals/terms-of-use
    "asx.com.au",
    "asxonline.com",
    # The other big exchanges' own sites. Their terms haven't been checked, so stay off them.
    "nasdaq.com",
    "nyse.com",
    "londonstockexchange.com",
    "jpx.co.jp",
    "hkex.com.hk",
    # Yahoo Finance data is for personal use only, so it doesn't suit a public project.
    "yahoo.com",
    # Forums: posts there are opinion and rumour, not a source for a fact.
    "hotcopper.com.au",
    "reddit.com",
]

# How the agent introduces itself to the websites it reads.
USER_AGENT = "asx-research-agent/0.1 (personal research project)"
