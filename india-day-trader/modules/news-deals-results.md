# News, deals and results (india-news, india-deals, india-results)

## News (india-news)

Before a setup becomes a trade, check what is new on the stock in the last 24 hours.

- Sources: NSE corporate announcements and board-meeting intimations (the
  company's own filings: they win over headlines), corporate actions (ex-dates),
  then Indian business news (ET, Moneycontrol, Mint, Business Standard, CNBC-TV18).
- Tag each item: results, order win, deal (acquisition, stake, block/bulk deal),
  rating (upgrade/downgrade, target price), regulatory (SEBI, RBI, CCI, NCLT,
  penalty, raid), capital (QIP, OFS, rights, NCDs, preferential), people (CEO/MD
  change, resignations), corporate (dividend, split, bonus, buyback), risk
  (fraud, default, auditor exit, pledge), macro (Nifty, FII, RBI policy, crude, rupee).
- **MOVING**: 3% or more from the previous close. A big move with no news is worth saying.
- Headlines are leads. Open the filing or the story before saying something
  happened; never summarise a paywalled story you could not read.
- One line per item that matters, and one line on why it matters to the trade
  ("results tomorrow: today's trade must be out by 15:10 anyway").

## Bulk and block deals, insider trades (india-deals)

This is the Indian version of "watch who is buying": big investors and company
insiders, from NSE's public disclosures.

- **Bulk deal**: one client trades more than 0.5% of a company's shares in a day.
  NSE publishes them after the close (`bulk.csv`).
- **Block deal**: a large negotiated trade in NSE's separate block-deal windows (`block.csv`).
- **Insider trades (SEBI PIT)**: promoters, directors and employees must disclose
  trades; the company tells the exchange within 2 trading days. Read the mode:
  market purchase/sale matters most; ESOPs, gifts, pledges and inter-se transfers
  are not market views.
- Promoter buying, a known mutual fund or foreign institution buying a block, and
  promoter selling or pledging are the items worth saying.
- Say it plainly: these are disclosed trades, already a day or more old. One side's
  buy is someone else's sell. They are a reason to look at a chart, not a signal.
  Many bulk deals are proprietary/HFT firms buying and selling the same day (equal
  buy and sell from one client = no view).

## Results (india-results)

- Indian fiscal year: April-March. Apr-Jun = Q1, Jul-Sep = Q2, Oct-Dec = Q3,
  Jan-Mar = Q4. Quarter ending Sep 2026 = Q2 FY27.
- Show revenue, operating profit, net profit, EPS, margins, growth against the
  same quarter a year earlier (many businesses are seasonal). Flag when net profit
  is above operating profit (other income or one-offs inside).
- Watch the currency: some companies (Infosys, Wipro) report in USD to data
  vendors. Say Rs crore or USD million, never mix.
- **The date matters most for a day trader**: a results board meeting during the
  session or after the close means gap risk. Intraday trades close by 15:10, so a
  results announcement after hours does not touch them, but results during market
  hours can move the stock 5-10% in minutes: skip or size down.
- The official numbers are the results filed on NSE; data sites can lag or differ
  (consolidated vs standalone). Say which you used.
