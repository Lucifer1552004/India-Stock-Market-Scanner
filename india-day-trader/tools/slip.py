"""india-slip: turn a checked order into plain broker-app steps, and keep your trade journal.

It never talks to a broker. You place every order yourself."""
import argparse
import json

import common as C
import risk as R


def verdict_for(o, now):
    st = C.tread("state/risk.json") or {}
    v = st.get(C.fingerprint(o))
    if not v:
        return "NOT CHECKED", "run  python idt.py risk  first"
    if v["date"] != now.date().isoformat():
        return "STALE", "checked on %s, not today: run the risk check again" % v["date"]
    if v["verdict"] != "PASS":
        return "BLOCKED", "; ".join(v["errors"])
    return "READY", "risk check PASS at %s" % v["at"][11:16]


def render(o, i, n, now):
    status, why = verdict_for(o, now)
    p = o.get("plan") or {}
    long_ = (o.get("position") or ("long" if o["side"] == "buy" else "short")) == "long"
    open_side, close_side = ("BUY", "SELL") if long_ else ("SELL", "BUY")
    lines = ["ORDER SLIP %d of %d  %s  [%s: %s]" % (i, n, o["symbol"], status, why)]
    if o.get("closes"):
        lines += ["  CLOSE the position: %s %d %s, NSE, Intraday (MIS), MARKET." % (o["side"].upper(), o["qty"], o["symbol"]),
                  "  First cancel your open stop-loss order for %s, or it can fill too and open a new position." % o["symbol"]]
        return "\n".join(lines), status
    ot = "LIMIT at Rs %.2f" % o["limit_price"] if o.get("order_type") == "LIMIT" else "MARKET"
    sl = o["stop_loss"]
    tick = C.tick_for(sl)
    sl_limit = C.round_tick(sl * (0.995 if long_ else 1.005), tick, "down" if long_ else "up")
    lines += [
        "  Step 1  Entry:   %s %d %s on NSE, product Intraday (MIS), %s." % (open_side, o["qty"], o["symbol"], ot),
        "  Step 2  Stop:    right after it fills, %s %d, Intraday, order type SL-M, trigger Rs %.2f" % (close_side, o["qty"], sl),
        "                   (or type SL: trigger Rs %.2f, limit Rs %.2f if your app has no SL-M)." % (sl, sl_limit),
        "  Step 3  Target:  Rs %.2f. Use your app's GTT/OCO if it has one; otherwise set a price alert" % o["target"],
        "                   (python idt.py alerts add --from-plan) and close by hand. Never leave a stop AND a",
        "                   separate target order both open without OCO: if both fill you end up %s." % ("short" if long_ else "long"),
        "  Step 4  Out by %s IST whatever happens (broker auto-square-off around %s, with a fee)." % (
            p.get("flat_by") or "15:10", p.get("broker_square_off") or "15:20"),
        "  Risk:   about %s if the stop fills at Rs %.2f, charges included. It can fill worse." % (C.inr(p.get("max_loss") or 0), sl),
        "  Why:    %s" % o.get("why", ""),
    ]
    if not long_:
        lines.append("  Short:  an intraday short MUST be bought back today, or the exchange auction can cost a lot more.")
    lines.append("  After you place it, record it:  python idt.py slip took --index %d --price <your fill price>" % i)
    return "\n".join(lines), status


def cmd_show(a, cfg, now):
    doc = C.tread("orders.json") or {}
    orders = doc.get("orders") or []
    if not orders:
        C.die("No orders. Run:  python idt.py size --write   then   python idt.py risk", 1)
    ready = 0
    for i, o in enumerate(orders, 1):
        text, status = render(o, i, len(orders), now)
        print(text + "\n")
        ready += status == "READY"
    print("Nothing was sent anywhere. You place the order yourself, in your broker's app, only if you decide to.")
    return 0 if ready else 1


def cmd_took(a, cfg, now):
    doc = C.tread("orders.json") or {}
    orders = doc.get("orders") or []
    if not (1 <= a.index <= len(orders)):
        C.die("No order #%d in trader/orders.json." % a.index, 1)
    o = orders[a.index - 1]
    status, why = verdict_for(o, now)
    j = R.journal()
    qty = a.qty or o["qty"]
    if o.get("closes"):
        return record_exit(j, o["symbol"], qty, a.price, "flatten", now)
    p = o.get("plan") or {}
    pos = o.get("position") or ("long" if o["side"] == "buy" else "short")
    stop = o["stop_loss"]
    bp, sp = (a.price, stop) if pos == "long" else (stop, a.price)
    max_loss = qty * abs(a.price - stop) + C.costs(qty, bp, sp, cfg)["total"]
    t = {"date": now.date().isoformat(), "time": C.fmt_hm(now.time()), "symbol": o["symbol"], "position": pos,
         "qty": qty, "price": a.price, "stop": stop, "target": o["target"], "max_loss": round(max_loss, 2),
         "risk_check": status, "fingerprint": C.fingerprint(o), "status": "open", "exits": [], "note": a.note}
    j["trades"].append(t)
    C.twrite("state/journal.json", j)
    print("Recorded: %s %s %d @ Rs %.2f at %s IST. Max loss at the stop about %s." % (
        "BOUGHT" if pos == "long" else "SHORTED", o["symbol"], qty, a.price, t["time"], C.inr(max_loss)))
    if status != "READY":
        print("Note: this order was %s (%s)." % (status, why))
    print("Set the alerts:  python idt.py alerts add --from-plan")
    return 0


def record_exit(j, sym, qty, price, reason, now):
    sym = sym.upper()
    left = qty
    for t in j["trades"]:
        if t["symbol"] != sym or t.get("status") != "open":
            continue
        open_q = t["qty"] - sum(x["qty"] for x in t["exits"])
        q = min(open_q, left)
        if q <= 0:
            continue
        t["exits"].append({"time": C.fmt_hm(now.time()), "date": now.date().isoformat(), "qty": q, "price": price, "reason": reason})
        if q == open_q:
            t["status"] = "closed"
        left -= q
        if left == 0:
            break
    if left == qty:
        C.die("No open %s position in your journal." % sym, 1)
    C.twrite("state/journal.json", j)
    print("Recorded exit: %s %d @ Rs %.2f (%s).%s" % (sym, qty - left, price, reason,
                                                      " %d more than your journal had open, ignored." % left if left else ""))
    return 0


def trade_result(t, cfg):
    sgn = 1 if t["position"] == "long" else -1
    gross, charges, out_q = 0.0, 0.0, 0
    for x in t["exits"]:
        gross += sgn * (x["price"] - t["price"]) * x["qty"]
        bp, sp = (t["price"], x["price"]) if sgn > 0 else (x["price"], t["price"])
        charges += C.costs(x["qty"], bp, sp, cfg)["total"]
        out_q += x["qty"]
    risk = abs(t["price"] - t["stop"]) * t["qty"]
    return gross, charges, (gross / risk if risk else 0), out_q


def cmd_log(a, cfg, now):
    j = R.journal()
    day = a.date or now.date().isoformat()
    ts = [t for t in j["trades"] if t["date"] == day]
    if not ts:
        print("No trades recorded for %s." % day)
        return 1
    tot_g = tot_c = 0.0
    for t in ts:
        g, c, r, oq = trade_result(t, cfg)
        tot_g += g
        tot_c += c
        print("%s %-6s %-12s %4d @ %.2f  stop %.2f  %s  %s" % (
            t["time"], t["position"].upper(), t["symbol"], t["qty"], t["price"], t["stop"],
            ("closed: %+.2fR, %s gross, %s charges" % (r, C.inr(g, sign=True), C.inr(c))) if t["status"] == "closed"
            else "OPEN (%d of %d still open)" % (t["qty"] - oq, t["qty"]),
            "risk check " + t.get("risk_check", "?")))
    print("Day %s: %d trades, recorded result %s after about %s charges (your own fills, estimated charges)." % (
        day, len(ts), C.inr(tot_g - tot_c, sign=True), C.inr(tot_c)))
    mdl = C.max_daily_loss(cfg)
    used = sum(t.get("max_loss") or 0 for t in ts)
    if mdl:
        print("Risk used today: %s of your %s daily limit (counted at each entry's stop)." % (C.inr(used), C.inr(mdl, 0)))
    return 0


def cmd_flatten(a, cfg, now):
    j = R.journal()
    pos = R.open_positions(j)
    syms = [a.symbol.upper()] if a.symbol else [s for s, q in pos.items() if q]
    orders = []
    for s in syms:
        q = pos.get(s, 0)
        if not q:
            print("No open %s position in your journal." % s)
            continue
        orders.append({"symbol": s, "exchange": "NSE", "date": now.date().isoformat(),
                       "side": "sell" if q > 0 else "buy", "qty": abs(a.qty or q), "product": "MIS",
                       "order_type": "MARKET", "limit_price": None, "stop_loss": None, "target": None,
                       "closes": True, "position": "long" if q > 0 else "short",
                       "why": "flat by %s: close the open %s position" % (cfg.get("flat_by"), s)})
    if not orders:
        return 1
    C.twrite("orders.json", {"as_of": now.isoformat(), "orders": orders})
    print("Wrote %d closing order(s) to %s. Next: python idt.py risk   then   python idt.py slip show" % (len(orders), C.path("orders.json")))
    return 0


def main(argv):
    p = argparse.ArgumentParser(prog="idt.py slip")
    p.add_argument("mode", choices=["show", "took", "exit", "flatten", "log"])
    p.add_argument("--index", type=int, default=1), p.add_argument("--qty", type=int)
    p.add_argument("--price", type=float), p.add_argument("--symbol")
    p.add_argument("--reason", default="manual", choices=["stop", "target", "manual", "flat", "flatten"])
    p.add_argument("--note"), p.add_argument("--date")
    p.add_argument("--now"), p.add_argument("--config")
    a = p.parse_args(argv)
    cfg = C.load_config(a.config)
    now = C.now_ist(a.now)
    if a.mode in ("took", "exit") and a.price is None:
        C.die("Give your fill price: --price 1234.50", 1)
    if a.mode == "exit":
        if not a.symbol:
            C.die("Which stock? --symbol RELIANCE", 1)
        j = R.journal()
        qty = a.qty or abs(R.open_positions(j).get(a.symbol.upper(), 0))
        return record_exit(j, a.symbol, qty, a.price, a.reason, now)
    return {"show": cmd_show, "took": cmd_took, "flatten": cmd_flatten, "log": cmd_log}[a.mode](a, cfg, now)
