# The first real run: BHP

> **A real run, not a sample.** 24 December 2026, on a laptop, using a Claude plan and the default settings at the time (Claude Sonnet 5.6, medium effort). The facts and questions are exactly as the agent wrote them. The quotes it saved are left out here, because they belong to the publishers.

```bash
.venv/bin/python research.py BHP
```

| | |
|---|---|
| Steps | 14 |
| Drafts sent back by the checks | 1 |
| Why it stopped | The brief passed every check |
| Cost | Part of the plan's limits. Through the API it would be about US$0.41 |

## What it wrote

- **Results:** BHP reported underlying attributable profit of US$13.2 billion for the year to 30 June, up 30%. [1]
- **Money raised or returned:** BHP declared a final dividend of 99 US cents a share, taking the full-year payout to US$1.72, the highest in four years. [1]
- **Other:** On 3 December 2026 BHP announced a final investment decision and US$4.3 billion for its 50% share of Stage 1 of the Vicuña copper-gold project, with first production targeted for the second half of 2030. [2]
- **Risk:** The total Vicuña Stage 1 cost estimate rose to US$8.7 billion from a scoping study figure of US$7.1 billion. [2]
- **Operations:** September quarter copper production fell 19% to 401 kt, while FY27 copper guidance stayed at 1,650–1,800 kt. [3]
- **Risk:** BHP recorded two fatalities in the September quarter, at Escondida and Peak Downs. [3]
- **Risk:** Around 150 workers at BHP's Port Hedland operations staged a two-day strike on 8–9 August. [4]
- **People:** Brandon Craig became chief executive in July. [1]

**Still open**

- Has the Port Hedland dispute been resolved since the 8 September talks, which one source says ended without agreement?
- Has there been new friction with China Mineral Resources Group since the earlier dispute was reported settled in April?
- Have there been any Samarco court developments in the last six months?
- Were there other material announcements, particularly after 3 December?

**Its sources**

1. [Mining Weekly, 18 August 2026](https://www.miningweekly.com/article/bhp-profit-tops-estimates-as-copper-powers-growth-to-pay-highest-dividend-in-4-years-2026-08-18)
2. [Kalkine](https://kalkine.com/news/announcements/bhp-approves-us43-billion-vicuna-stage-1-copper-investment)
3. [Motley Fool Australia, 20 October 2026](https://www.fool.com.au/2026/10/20/bhp-q1-update-steady-guidance-stronger-prices-focus-on-safety/)
4. [Cyprus Shipping News, 17 September 2026](https://cyprusshippingnews.com/2026/09/17/capesize-market-review-brazils-ore-corridors-the-el-nino-rainfall-divide-and-contracting-against-the-c3/)

## Was it right?

The facts were compared with other sources afterwards, with Claude's help. All eight held up. Seven match BHP's own releases:

- [Full-year results](https://www.bhp.com/-/media/documents/media/reports-and-presentations/2026/260818_bhpresultsfortheyearended30june2026_exchangerelease.pdf): the profit and the dividends
- [Vicuña decision](https://www.bhp.com/news/media-centre/releases/2026/12/vicuna): the investment, the cost and the 2030 target
- [September quarter review](https://www.bhp.com/-/media/documents/media/reports-and-presentations/2026/261020_bhpoperationalreviewforthequarterended30september2026-pdf.pdf): copper and the two deaths
- [New chief executive](https://www.bhp.com/news/media-centre/releases/2026/03/brandon-craig-to-succeed-mike-henry-as-bhp-ceo): the July start

The strike matches [a news report from that weekend](https://thenightly.com.au/business/bhp-strikes-workers-at-bulk-iron-ore-export-operation-downing-tools-this-weekend-after-negotiation-gridlock-c-22694983). The figure of 150 workers came from the unions.

## What it got wrong anyway

Being right isn't the same as proving it. The run showed four problems:

| Problem | What changed |
|---|---|
| It wrote "US$" and "US cents" where the quotes only said "$" and "cents". It guessed correctly, but the checks should have stopped a guess | A new check sends a brief back if it names a currency that its quote doesn't |
| Every source was news or commentary. None was BHP's own, though BHP publishes all of this | The instructions now say to search for the company's own pages first, and to say so if none would open |
| The heading said "(ASX: BHP)" twice | Fixed in the code |
| Nothing recorded which pages it tried, so there was no way to see why it missed BHP's site | Each run now saves its steps next to the brief |

One gap is still open. Some facts name a month or quarter that isn't in the quote. For "became chief executive in July", the quote said "last month" in an August article. The checks only compare digits, so they missed it. A second agent that reads each quote for meaning is on the list to catch this kind of thing.

The changes have been tested with a pretend Claude. They haven't had a real run yet.

*General information only, not financial advice.*
