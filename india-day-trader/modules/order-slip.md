# The order slip and the journal (india-slip, india-alerts)

The original US pack sent orders to a broker. This one never does: the user places
every order in their own app (Zerodha Kite, Groww, Upstox, Angel One, Dhan, ICICI,
HDFC Sky, etc.). The slip tells them exactly what to tap. Only after a PASS.

## Slip for a long (mirror it for a short: SELL first, BUY to cover)

```
ORDER SLIP  RELIANCE  [READY: risk check PASS at 09:36]
  Step 1  Entry:   BUY 67 RELIANCE on NSE, product Intraday (MIS), MARKET.
  Step 2  Stop:    right after it fills, SELL 67, Intraday, order type SL-M, trigger Rs 1335.70
                   (or type SL: trigger Rs 1335.70, limit Rs 1329.00 if your app has no SL-M).
  Step 3  Target:  Rs 1357.00. Use your app's GTT/OCO if it has one; otherwise set a price alert
                   and close by hand. Never leave a stop AND a separate target order both open
                   without OCO: if both fill you end up short.
  Step 4  Out by 15:10 IST whatever happens (broker auto-square-off around 15:20, with a fee).
  Risk:   about Rs 554.40 if the stop fills at Rs 1335.70, charges included. It can fill worse.
```

- Product: **Intraday / MIS** (not CNC/Delivery). Exchange: **NSE**.
- The SL limit price sits a little beyond the trigger (0.5%) so it fills in a fast move.
- For a short: Step 1 SELL (Intraday), Step 2 BUY SL-M with the trigger above.
  Add: "an intraday short MUST be bought back today."
- If the user's app supports a bracket/cover order or OCO for intraday, they can use
  it; the levels are the same.
- One slip at a time. Never "yes to all".

## Journal

After they place it: `slip took --price <fill>` (records time, qty, stop, max loss).
When it exits: `slip exit --symbol S --price P --reason stop|target|manual|flat`.
`slip log` shows the day: each trade in R and rupees from their own fills, charges
estimated, and how much of the daily loss limit was used. In web mode, keep the
same record in the chat: entry time and price, qty, stop, target, exit, result in R.

## Alerts

`alerts add --from-plan` sets three: the stop, the target, and the flat-by time
(15:10). `alerts check` (every few minutes) rings each once. A stop or target alert
means: check the broker app, did the order fill? Record it. A flat-by alert means:
close anything still open now. Quotes are delayed; an alert is information, never
an order. In web mode, tell the user to set the same three alerts in their broker
app (every Indian broker app has price alerts) and a phone alarm for 15:10.
