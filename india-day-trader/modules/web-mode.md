# Web mode: a stock name in, a checked trade idea out

Use this when the Python tools cannot reach the internet (claude.ai on a phone or
any browser, the free plan). You get the data with **web search**, then follow the
same method as the tools. The user should never have to paste a screenshot: search
first. A TradingView screenshot or a quote they paste is a bonus, and beats search
for exact intraday levels.

## 1. Searches to run (in parallel where you can)

Replace SYMBOL / Company with the stock. Prefer NSE, Moneycontrol, Economic Times,
Business Standard, Livemint, Trendlyne, Screener, Tickertape, Chittorgarh; the
broker's own pages (Zerodha, Groww, Upstox) are fine for quotes.

| need | search |
| --- | --- |
| price now | `SYMBOL share price today NSE` (last price, change %, day high/low, previous close, volume) |
| market context | `Nifty 50 today`, `India VIX today`, `Bank Nifty today` |
| the previous session | `SYMBOL previous close high low` (for previous-day high/low and pivots) |
| opening range | after 09:30: `SYMBOL intraday chart today` or ask the user for the 09:15-09:30 high and low |
| news | `Company news today`, `Company share news` (last 24 hours only) |
| filings | `Company NSE announcement`, `Company board meeting results date` |
| deals | `SYMBOL bulk deal`, `SYMBOL block deal`, `NSE bulk deals today` |
| insiders | `Company insider trading SAST promoter buying selling` |
| eligibility | `SYMBOL price band circuit limit`, `NSE ASM GSM list SYMBOL`, `SYMBOL series EQ BE` |
| results | `Company Q2 FY27 results revenue profit` (Indian fiscal year: Apr-Jun = Q1) |
| flows (optional) | `FII DII data today` |

Note the time and source of each number. If two sources disagree, say so and use
the more official one (NSE > exchange-data sites > news).

## 2. Levels you can compute from daily numbers

With yesterday's high H, low L, close C (and today's open O if the market is open):

- Classic pivot P = (H + L + C) / 3; R1 = 2P - L; S1 = 2P - H; R2 = P + (H - L); S2 = P - (H - L).
- Previous-day high (PDH) and low (PDL): a 5-minute close above PDH is a long
  trigger, below PDL a short trigger.
- Gap = (O / C - 1) x 100. A gap over 2% often fades or runs hard; treat as higher risk.
- Circuit limits (if the band is known): C x (1 +/- band%). Not for "No Band" F&O stocks.

## 3. The opening range in web mode

The opening range (09:15-09:30 high and low) is the core setup. Search results
rarely show it. In order of preference: the user's screenshot or numbers ("what were
the high and low of the first 15 minutes?"), an intraday chart page in the results,
or else fall back to PDH/PDL and say the opening range was not available.

Before 09:30: give a **plan for the open**: "if the first 15-minute range is X to Y
and a 5-minute candle closes above Y, the long entry is...", with levels to watch
(PDH, PDL, pivots). The user confirms after 09:30.

## 4. Do the method

Then follow SKILL.md Step 2 exactly: eligibility, news, setup, entry/stop/target
(rounded to the tick), charges, size, risk check, order slip. If code execution
works, run the calculators with your numbers for exact results:

```bash
python3 tools/idt.py exit plan --symbol SBIN --side long --entry 1138.15 --or-high 1135 --or-low 1124.5 --entry-time 09:45 --write
python3 tools/idt.py size --write      # needs trader/config.json: write {"capital_inr": ...} first
python3 tools/idt.py risk
python3 tools/idt.py slip show
python3 tools/idt.py costs --qty 40 --buy 1138.15 --sell 1159.50
```

(`trader/` is created in the current folder. In a fresh sandbox, write the user's
rules to `trader/config.json` first. The risk check uses the real clock: pass
`--now "YYYY-MM-DD HH:MM"` in IST if the sandbox clock is not IST.)

If code does not run, do the arithmetic in the answer, step by step.

## 5. Honesty lines for web mode (say them once)

- "Prices are from web search at HH:MM IST and are delayed: check the live price in
  your broker app before acting."
- "No Time Machine replay was run (it needs the PC tools)."
- If you could not find something (opening range, circuit band, ASM status), say
  so in one line and tell the user how to check it in their broker app.
