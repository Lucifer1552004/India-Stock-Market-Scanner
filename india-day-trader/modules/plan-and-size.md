# Entry, stop, target, odds and size (india-exit, india-timemachine, india-budget)

## Stop and target, before the entry

| stop rule | long | short |
| --- | --- | --- |
| `or-mid` (default for opening range) | range midpoint | range midpoint |
| `or-far` | range low | range high |
| `pct:X` | X% below entry | X% above entry |
| `atr:K` | K x ATR(14 five-minute candles) below | above |
| `price:X` | your price | your price |

- Round the stop AWAY from the entry to the NSE tick (down for a long, up for a
  short). Risk a share = |entry - stop|. Target = entry +/- R x risk, rounded to the
  tick. Default 2R.
- Refuse: a stop on the wrong side, a target on the wrong side, a stop closer than
  0.1% of the price (the spread and normal wiggle will hit it), an entry at or after
  the flat-by time (15:10).
- Example (RELIANCE long, 11 Nov 2026): entry 1,342.80, range 1,330.60-1,340.90,
  midpoint 1,335.75 rounds down to 1,335.70; risk 7.10; 2R target 1,357.00.
- Example (RELIANCE short, 19 Nov 2026): entry 1,355.00, range 1,355.20-1,366.70,
  midpoint 1,360.95 rounds up to 1,361.00; risk 6.00; 1.5R target 1,346.00.

## The Time Machine (Tool mode only)

`timemachine run` replays the rest of the session 10,000 times from the stock's
own 5-minute candles of the last 60 days (same time of day +/- 2 candles), stop
checked before target in each candle, and re-runs the same rule on every past
session. It prints target-first, stop-first, neither, green, the price range at
the end time, average R, the history, and a verdict:

- break-even win rate for a target of R is 1 / (1 + R): 50% at 1R, 33% at 2R.
- within 5 points of break-even: "Close to a coin flip" (1R) / "Close to break-even";
  5-15 points: "Leans toward the target/stop"; more: "Strongly toward ...".

Real run (RELIANCE long above, seed 19, 49 sessions): target first 24.5%, stop first
58.8%, neither 16.7%; history 26 fires, 7 target, 11 stop. Verdict: close to
break-even. That honest answer is the point. Repeat the verdict exactly; it is a
simulation, not a prediction.

## Size in rupees

Shares = the smallest of:

| limit | shares |
| --- | --- |
| max loss | largest qty where qty x risk + round-trip charges at the stop <= max loss per trade |
| position cap | capital x leverage x max_position_pct / entry |
| max order | max_order_inr / entry (if set) |
| margin | (capital - cash buffer) x leverage / entry |

Then refuse if: zero shares, under the minimum order, or **reward:risk after
charges** below the minimum (charges matter a lot on small risk: RELIANCE short
above at 1.5R is only 1.09 after charges with 66 shares). Size at the worse of the
plan price and a fresh quote.

Example (Rs 1,00,000 capital, 1% = Rs 1,000 max loss, 1x leverage, 10% buffer):
RELIANCE long, risk 7.10: max loss allows 125, margin allows 67 -> **67 shares**
(Rs 89,967.60). At the stop: Rs 475.70 + Rs 78.70 charges = Rs 554.40. At the
target: Rs 871.65 after charges, reward:risk 1.57. With 5x leverage the max-loss
limit decides: 125 shares.

## Charges for one intraday round trip (defaults)

brokerage min(Rs 20, 0.03%) per order; STT 0.025% of the sell value (rounded to the
rupee); NSE transaction 0.00297% of both sides; SEBI Rs 10/crore; stamp duty 0.003%
of the buy value (rounded); GST 18% of (brokerage + transaction + SEBI). For 67
RELIANCE at 1,342.80 -> 1,335.70: 40 + 22 + 5.33 + 0.18 + 3 + 8.19 = Rs 78.70.
