# Setups (india-scanner, india-entry)

A setup is a rule. A match is not a prediction. Long and short are mirror images.

## Opening-range breakout / breakdown (the default intraday setup)

- **Range**: high and low of the first 15 minutes, 09:15-09:30 (three 5-minute
  candles: 09:15, 09:20, 09:25). `--or-minutes 30` for a 30-minute range.
- **Long trigger**: the first completed 5-minute candle after the range that
  CLOSES above the range high. **Short trigger**: CLOSES below the range low.
  A wick through the level is not a trigger. A close exactly at the level is not beyond it.
- **Time**: the trigger time is the candle's close (the 09:30 candle closes 09:35).
  The earliest possible trigger is 09:35. Only closed candles count.
- **Volume (optional)**: trigger candle volume at least 1-1.5x the range candles'
  average. The 09:15 candle holds the pre-open auction, so it is heavy by nature.
- **Expires** at the no-new-entries time (14:45 default). One trigger per day: the first.
- **Late**: if the trigger is more than one candle old, say so: the price has moved,
  it is a different trade.

Example (real data, RELIANCE, Wed 11 Nov 2026): range 1,330.60 to 1,340.90. The
09:30 candle closed 1,342.80, above 1,340.90: long trigger at 09:35. On Thu 19 Nov
the range was 1,355.20 to 1,366.70 and the 09:30 candle closed 1,355.00, below the
low: short trigger at 09:35.

## Daily-chart setups (before the open)

Computed on daily closes, liquid stocks only (price >= Rs 50, previous session
turnover >= Rs 10 crore, not a 2%/5% band):

| setup | side | rule |
| --- | --- | --- |
| breakout_20d | long | last close above every close of the 20 sessions before |
| breakdown_20d | short | last close below every close of the 20 sessions before |
| bull_flag | long | up >10% over 10 sessions, then 5 closes inside a 5% range |
| bear_flag | short | down >10% over 10 sessions, then 5 closes inside a 5% range |
| reclaim_ma20 | long | back above the 20-day average |
| lost_ma20 | short | fell below the 20-day average |
| oversold / oversold_bounce | long | RSI(14) under 30 / was under 30 and closed up |
| overbought | short | RSI(14) over 70 |

A daily setup tells you what to watch at the open, not when to enter: the entry
still comes from an intraday trigger (opening range or previous-day high/low).

## Previous-day high / low (good in web mode)

Long: a 5-minute close above yesterday's high. Short: below yesterday's low. Stop
on the other side of the trigger candle or 0.5-1% away; target 2R.

## What makes a setup weaker (say it)

- Nifty moving hard the other way; India VIX high (above ~20) or jumping.
- A results day, board meeting, or big news pending; an ex-date today.
- Small price band, ASM/GSM, low turnover, a big gap at the open (> 2%).
- The move already ran: price far beyond the level (> 1% for large caps).
