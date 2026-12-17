# Tool mode: every command

All tools are standard-library Python 3.8+, one launcher: `tools/idt.py`. Files go in
`trader/` in the current folder (or `$IDT_HOME`). Every tool takes `--help`,
`--now "YYYY-MM-DD HH:MM"` (IST) to replay a past moment, and most take `--json`.

| step | command | writes |
| --- | --- | --- |
| first time | `idt.py setup` (asks capital and rules) | `trader/config.json` |
| context | `idt.py market` (open/closed, Nifty, Bank Nifty, India VIX, next holidays) | |
| universe | `idt.py scan universe` (NSE EQ list + price bands, weekly) | `trader/universe.txt` |
| pre-market | `idt.py scan daily` (20-day breakout/breakdown, bull/bear flag, MA20 reclaim/loss, RSI oversold/overbought) | `trader/watchlist.json` |
| all at once | `idt.py morning` (market + daily scan + news on top hits + deals) | |
| after 09:35 | `idt.py scan orb` (opening-range breakouts and breakdowns) | `trader/watchlist.json` |
| news | `idt.py news --tickers SBIN TCS` (Google News India + NSE announcements, board meetings, corporate actions + today's move) | `trader/state/news.json` |
| deals | `idt.py deals` (bulk + block deals), `idt.py deals insider --read` (SEBI PIT filings) | |
| results | `idt.py results SBIN` (quarters, growth, margins, board meetings) | |
| entry | `idt.py entry check SBIN --write`, `entry watch SBIN`, `entry watchlist` | `trader/entry.json` |
| plan | `idt.py exit plan --write` (`--stop or-mid|or-far|price:X|pct:X|atr:K --target 2R|price:X`) | `trader/plan.json` |
| odds | `idt.py timemachine run` (10,000 replays, seed 19, plus history) | `trader/timemachine.json` with `--write` |
| size | `idt.py size --write` (`--limit` for a limit order) | `trader/orders.json` |
| check | `idt.py risk` | `trader/state/risk.json` |
| slip | `idt.py slip show` | |
| journal | `slip took --price P`, `slip exit --symbol S --price P --reason stop|target|manual|flat`, `slip flatten`, `slip log` | `trader/state/journal.json` |
| alerts | `alerts add --from-plan`, `alerts check`, `alerts quote SBIN --write`, `alerts clock` | `trader/alerts.json`, `trader/prices.json` |
| charges | `idt.py costs --qty 40 --buy 1138.15 --sell 1159.50` | |

Read the output to the user in plain words. Repeat the Time Machine's verdict
lines exactly as printed, and say the seed. Exit code 0 means "found / passed",
1 means "nothing / blocked / refused" (the reason is printed).

Data sources: Yahoo Finance chart and spark endpoints for NSE symbols (`.NS`),
NSE's public archive files (`EQUITY_L.csv`, `sec_list.csv`, `bulk.csv`,
`block.csv`) and RSS feeds (announcements, board meetings, insider trading,
corporate actions), Google News RSS (India edition). All free and unofficial
except NSE's own files. Yahoo's 5-minute bars usually stop at 15:15-15:20, so the
Time Machine ends replays at the user's flat-by time (15:10) or earlier, and says so.

Scheduling: during the session, `alerts check` every few minutes and `news` every
15-30 minutes (Claude Code `/loop 5m ...`, or Task Scheduler / cron on a PC).
Never act on an alert for the user: an alert is information.
