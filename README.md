# Day Trader Skill for India

Intraday trade ideas for the Indian stock market (NSE cash segment, MIS, long and
short), as a Claude skill plus free Python tools. Name a stock and get the setup,
the news, bulk/block deals and insider trades, the entry, the stop and target
before you enter, the honest odds, the size in rupees after every Indian charge, a
PASS/BLOCK against your rules and NSE's, and an order slip you place yourself.

An India port of [The Day Trader skill](https://github.com/Jakeschincariol/day-trader-skill)
(US markets): same method, rebuilt for NSE.

**Start with [SETUP-GUIDE.md](SETUP-GUIDE.md).**

## The modules

| module | job | India-specific |
| --- | --- | --- |
| india-scanner | universe, pre-market daily scan, opening-range scan | NSE EQ list + price bands, 09:15-09:30 range, breakouts AND breakdowns, Nifty / Bank Nifty / India VIX |
| india-news | what is new on your stocks | Google News India + NSE announcements, board meetings, corporate actions |
| india-deals | who is buying big | NSE bulk deals, block deals, SEBI PIT insider-trading filings |
| india-results | quarterly results | Indian fiscal quarters (Q2 FY27), Rs crore, board-meeting dates |
| india-entry | the moment to get in | 5-minute candle close beyond the range or a level, long or short, IST |
| india-exit | stop and target before entry | NSE tick sizes, 15:10 flat-by before the MIS square-off |
| india-timemachine | 10,000 replays + real history | built from the stock's own NSE 5-minute candles |
| india-budget | size in rupees | MIS leverage, STT, NSE fee, SEBI fee, stamp duty, GST, brokerage |
| india-risk | PASS / BLOCK | EQ series, circuit bands and limits, entry window, daily loss, trades/day |
| india-slip | what to tap in your broker app + journal | replaces the US auto-broker: you place every order |
| india-alerts | stop, target, 15:10, pre-open, opening bell | NSE holidays 2026, Muhurat |

## Ways to use it

- **Claude (free) on any device**: upload `upload-to-claude/india-day-trader.zip` as a
  skill. Claude searches the web for the data. See the guide.
- **Python on your PC**: `idt setup`, `idt morning`, `idt scan orb`, ... Standard
  library only, Python 3.8+, nothing to install.
- **Claude Code**: copy `india-day-trader/` into `~/.claude/skills/`.
- **Any chat**: paste `PASTE-ME.md`.

## Files

```
SETUP-GUIDE.md          step-by-step setup (start here)
PASTE-ME.md             the no-setup prompt for any chat
idt.bat / idt.sh        launchers for Windows / Mac-Linux
upload-to-claude/       india-day-trader.zip: the file to upload to Claude
india-day-trader/       the skill: SKILL.md, modules/*.md, tools/*.py, config.example.json
tests/                  offline tests on real NSE data (python -m unittest discover -s tests)
trader/                 created on first run: your config, plans, journal (keep it private)
```

## Data

Yahoo Finance (NSE prices, 5-minute candles, quarterly results), NSE's public
archive files and RSS feeds (stock list, price bands, bulk/block deals, insider
trading, announcements, board meetings), Google News India. Free and unofficial
except NSE's own files; prices are delayed. NSE holidays 2026 are from NSE circular
NSE/CMTR/71775 and checked against Nifty's trading days.

## Fine print

Education and tooling, not financial advice. Most intraday traders lose money (SEBI's
own studies say so). Nothing here places an order. A stop-loss is a plan, not a
guarantee; a circuit or a fast market can fill past it. Intraday shorts must be
bought back the same day. Charges are estimates. MIT licensed.
