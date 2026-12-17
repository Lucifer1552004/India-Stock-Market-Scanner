# How to write a trade idea

Short, numbers first, plain words. Rupees as "Rs 1,23,456" (Indian grouping) or "₹".
IST times. Use this shape for one stock:

```
SBIN, intraday idea, Thu 26 Nov 2026, 09:52 IST
Data: web search 09:50 IST (delayed: check the live price in your app)

Market    Nifty +0.4%, Bank Nifty +0.6%, India VIX 13.2 (calm). NSE open.
Stock     Rs 1,141.20 (+0.27%), EQ series, F&O stock (no fixed band). Not in ASM.
News      Nothing material in 24 h. No board meeting announced. No bulk/block deal.
Setup     Opening-range breakout LONG: range 1,129.10-1,139.00; the 09:45 candle
          closed 1,140.60 above 1,139.00 (trigger 09:50).
Plan      Entry 1,140.60 | Stop 1,134.00 (range midpoint, rounded down) | Target 1,153.80 (2R)
          Risk Rs 6.60 a share. Flat by 15:10.
Odds      No replay run (web mode). At 2R the target only has to come first 1 time in 3
          to break even; opening-range breakouts fail often, so treat this as uncertain.
Size      Capital Rs 1,00,000, max loss Rs 1,000 -> 78 shares (margin limit decides at 1x).
          At the stop: -Rs 514.80 - Rs 78.63 charges = -Rs 593.43. At target: +Rs 950.92 after charges.
Check     PASS: loss within limit, reward:risk 1.60 after charges, inside 09:30-14:45 window.
Slip      BUY 78 SBIN, NSE, Intraday (MIS), MARKET -> then SELL 78 SL-M trigger 1,134.00.
          Target 1,153.80: alert + close by hand (or GTT/OCO). Out by 15:10.
Verdict   Fits your rules. Your decision. Education, not advice.
```

For a skip, keep it to three lines: what you checked, why it does not fit, and what
would change your mind ("a 5-minute close above 1,139 with Nifty green").

For a scan, a table: symbol, setup, side, level, price, one reason, then ask the user
to pick ONE to analyse fully.

Always end a trade idea with the max loss in rupees and "your decision".
