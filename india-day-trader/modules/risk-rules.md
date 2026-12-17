# The risk check (india-risk): PASS or BLOCK

Every proposed order goes through these checks. A BLOCK is final for that order:
say every reason and the fix (fewer shares, a closer stop, wait for the window,
skip). Never change a limit yourself. Getting OUT (closing an open position) is
never blocked by a day limit, a window or a size rule.

| check | blocks an entry when |
| --- | --- |
| date | the order was made for another day |
| series | not EQ (BE/BZ are trade-for-trade: delivery only, no intraday) |
| band | the stock's price band is 2% or 5% (configurable `avoid_bands`) |
| circuit | a long within 1% of the upper circuit, a short within 1% of the lower circuit |
| stop | no stop-loss, or a stop on the wrong side |
| loss | qty x risk + charges at the stop > max loss per trade |
| reward:risk | after charges, below the minimum (1.5) |
| target | on the wrong side of the price (the move already happened) |
| size | under the minimum order or over the max order |
| position | over capital x leverage x max_position_pct |
| margin | margin needed (value / leverage), with today's other orders, > capital after the buffer |
| daily loss | today's entries' max losses + this one > the daily limit (3% of capital) |
| trades | max trades per day already taken (3) |
| duplicate | the same stock and side already taken today, or twice in one batch |
| window | market not open, before 09:30, after 14:45 (IST) |
| short | shorts switched off |
| blocked | on the user's blocked list |

Warnings (say them, do not block): flat-by not before the broker's square-off,
target beyond today's circuit, a stale quote not used, a short (must be bought back
today), the holiday list for the year not built in.

The entry the loss is measured from: the limit price, or the worse of the plan's
entry and a fresh quote (under 15 minutes old). A plan made at 09:35 cannot
understate the risk at 10:10 after the price ran.

A PASS means the order fits the rules. It is not advice and not a yes.

## Surveillance (check in web mode, or tell the user to check)

- **ASM / GSM** (Additional / Graded Surveillance Measure): NSE's lists of stocks
  with unusual moves. Brokers often block MIS on them and margins rise to 100%.
- **T2T / BE series**: every trade must be delivered; no intraday, no short.
- **F&O ban** affects derivatives, not the cash market, but signals crowded positions.
- **Upper/lower circuit**: when hit, trading can freeze one way. A long at the
  upper circuit or a short at the lower circuit may be impossible to exit.
