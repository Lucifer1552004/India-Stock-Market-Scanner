"""india-risk: PASS or BLOCK every proposed order against your limits and NSE's rules."""
import argparse
import datetime as dt
import json

import common as C


def journal():
    return C.tread("state/journal.json") or {"trades": []}


def open_positions(j):
    pos = {}
    for t in j["trades"]:
        if t.get("status") != "open":
            continue
        q = t["qty"] - sum(x["qty"] for x in t.get("exits", []))
        if q > 0:
            key = t["symbol"]
            sgn = 1 if t["position"] == "long" else -1
            pos[key] = pos.get(key, 0) + sgn * q
    return pos


def today_entries(j, day):
    return [t for t in j["trades"] if t.get("date") == day]


def check_order(o, i, cfg, now, uni, prices, j, batch_seen, running):
    errs, warns = [], []
    sym = (o.get("symbol") or "").upper()
    side = o.get("side")
    qty = o.get("qty")
    if not sym or side not in ("buy", "sell") or not isinstance(qty, int) or qty <= 0:
        errs.append("format: needs symbol, side buy/sell and a whole-number qty")
        return errs, warns, {}
    if o.get("date") and o["date"] != now.date().isoformat():
        errs.append("date: this order was made for %s, not today. Make a new plan" % o["date"])
    if o.get("product", "MIS") != "MIS":
        warns.append("product %s: this pack plans intraday (MIS) trades only" % o.get("product"))
    if o.get("order_type") == "LIMIT" and not o.get("limit_price"):
        errs.append("format: a LIMIT order needs a limit_price")
    pos = open_positions(j)
    held = pos.get(sym, 0)
    is_exit = bool(o.get("closes")) or (side == "sell" and held > 0 and qty <= held) or \
        (side == "buy" and held < 0 and qty <= -held)
    info = {"exit": is_exit}
    u = uni.get(sym)
    if u is None:
        if uni:
            errs.append("series: %s is not in the NSE EQ list (trader/universe.txt). BE/BZ stocks are "
                        "trade-for-trade: no intraday at all" % sym)
        else:
            warns.append("no universe file: run  python idt.py scan universe  so series and price bands are checked")
    band = C.band_pct((u or {}).get("band"))
    q = (prices.get("prices") or {}).get(sym) or {}
    if is_exit:
        # Getting out is never blocked by a day limit.
        open_q = max(held, 0) if side == "sell" else max(-held, 0)
        if qty > open_q:
            warns.append("exit: your journal shows %d open, this closes %d. Check your broker's positions screen "
                         "(and record entries with: python idt.py slip took)" % (open_q, qty))
        return errs, warns, info
    plan = o.get("plan") or {}
    position = o.get("position") or ("long" if side == "buy" else "short")
    if position == "short" and not cfg.get("allow_short", True):
        errs.append("short: shorts are switched off (allow_short: false)")
    if sym in [b.upper() for b in cfg.get("blocked") or []]:
        errs.append("blocked: %s is on your blocked list" % sym)
    if u and str(u.get("band")) in [str(b) for b in cfg.get("avoid_bands") or []]:
        errs.append("band: %s has a %s%% price band. Small-band stocks can freeze at the circuit and trap you"
                    % (sym, u.get("band")))
    entry = o.get("limit_price") if o.get("order_type") == "LIMIT" else plan.get("entry")
    src = "limit price" if o.get("order_type") == "LIMIT" else "the plan's entry"
    sgn = 1 if position == "long" else -1
    if o.get("order_type") != "LIMIT" and q.get("price") and q.get("as_of"):
        t = dt.datetime.fromisoformat(q["as_of"])
        age = (now - (t if t.tzinfo else t.replace(tzinfo=C.IST))).total_seconds() / 60
        if 0 <= age <= 15:
            if entry is None or sgn * (q["price"] - entry) > 0:
                entry, src = q["price"], "a fresh quote (%.0f min old)" % age
        else:
            warns.append("price: the saved quote is %.0f min old, not used" % age)
    if entry is None:
        errs.append("format: no entry price (plan.entry or limit_price)")
        return errs, warns, info
    stop, target = o.get("stop_loss"), o.get("target")
    info.update(entry=entry, src=src, stop=stop, target=target)
    if cfg.get("require_stop", True) and not stop:
        errs.append("stop: every entry needs a stop-loss")
    if stop and sgn * (entry - stop) <= 0:
        errs.append("stop: Rs %.2f is on the wrong side of the entry Rs %.2f" % (stop, entry))
    loss = None
    if stop and sgn * (entry - stop) > 0:
        bp, sp = (entry, stop) if position == "long" else (stop, entry)
        loss = qty * abs(entry - stop) + C.costs(qty, bp, sp, cfg)["total"]
        info["loss"] = loss
        ml = C.max_loss_per_trade(cfg)
        if ml and loss > ml + 0.005:
            errs.append("loss: %d x Rs %.2f + charges = %s at the stop, over your %s max loss per trade"
                        % (qty, abs(entry - stop), C.inr(loss), C.inr(ml, 0)))
        if target and sgn * (target - entry) > 0:
            bp2, sp2 = (entry, target) if position == "long" else (target, entry)
            rew = qty * abs(target - entry) - C.costs(qty, bp2, sp2, cfg)["total"]
            rr = rew / loss if loss else 0
            info["rr"] = rr
            if rr < float(cfg.get("min_reward_risk") or 0):
                errs.append("reward:risk: %.2f after charges, under your minimum %s" % (rr, cfg.get("min_reward_risk")))
        elif target:
            errs.append("target: Rs %.2f is on the wrong side of the entry Rs %.2f (the move already happened)" % (target, entry))
    # circuit limits
    pc = q.get("prev_close")
    if band and pc:
        upper, lower = pc * (1 + band / 100), pc * (1 - band / 100)
        info["circuit"] = (lower, upper)
        if position == "long" and entry >= upper * 0.99:
            errs.append("circuit: Rs %.2f is within 1%% of the upper circuit Rs %.2f (%g%% band): it can freeze" % (entry, upper, band))
        if position == "short" and entry <= lower * 1.01:
            errs.append("circuit: Rs %.2f is within 1%% of the lower circuit Rs %.2f (%g%% band): you may not be able to cover" % (entry, lower, band))
        if target and ((position == "long" and target > upper) or (position == "short" and target < lower)):
            warns.append("circuit: the target is beyond today's %s circuit" % ("upper" if position == "long" else "lower"))
    elif u and not band:
        pass  # No Band: F&O stock, dynamic limits
    # size, capital
    value = qty * entry
    capital = float(cfg.get("capital_inr") or 0)
    lev = max(1.0, float(cfg.get("leverage_x") or 1))
    if value < float(cfg.get("min_order_inr") or 0):
        errs.append("size: %s is under your minimum order" % C.inr(value))
    if cfg.get("max_order_inr") and value > float(cfg["max_order_inr"]):
        errs.append("size: %s is over your max order %s" % (C.inr(value), C.inr(cfg["max_order_inr"], 0)))
    if capital:
        cap = capital * lev * float(cfg.get("max_position_pct") or 100) / 100
        if value > cap + 0.01:
            errs.append("position: %s is over your cap %s" % (C.inr(value), C.inr(cap, 0)))
        avail = capital * (1 - float(cfg.get("cash_buffer_pct") or 0) / 100)
        need = value / lev + running["margin"]
        info["margin"] = value / lev
        if need > avail + 0.01:
            errs.append("margin: needs %s with today's other orders, you keep %s free after the buffer"
                        % (C.inr(need), C.inr(avail, 0)))
    else:
        errs.append("capital: set capital_inr in trader/config.json (python idt.py setup)")
    # day limits
    day = now.date().isoformat()
    te = today_entries(j, day)
    used = sum(t.get("max_loss") or 0 for t in te) + running["loss"]
    info["used"] = used
    info["trades_before"] = len(te) + running["count"]
    mdl = C.max_daily_loss(cfg)
    if mdl and loss and used + loss > mdl + 0.005:
        errs.append("daily loss: today's entries already risk %s; with this one %s, over your %s daily limit"
                    % (C.inr(used), C.inr(used + loss), C.inr(mdl, 0)))
    if len(te) + running["count"] >= int(cfg.get("max_trades_per_day") or 99):
        errs.append("trades: %d entries today already (max %s)" % (len(te) + running["count"], cfg.get("max_trades_per_day")))
    if any(t["symbol"] == sym and t.get("position") == position for t in te):
        errs.append("duplicate: you already took a %s %s today" % (position, sym))
    if (sym, side) in batch_seen:
        errs.append("duplicate: the same symbol and side twice in this batch")
    # the clock
    phase, text = C.market_phase(now, cfg)
    if phase != "open":
        errs.append("window: " + text)
    else:
        nb, na = cfg.get("no_entries_before"), cfg.get("no_entries_after")
        if nb and now.time() < C.hm(nb):
            errs.append("window: no new entries before %s IST (now %s)" % (nb, C.fmt_hm(now.time())))
        if na and now.time() > C.hm(na):
            errs.append("window: no new entries after %s IST (now %s)" % (na, C.fmt_hm(now.time())))
    fb, sq = C.hm(cfg.get("flat_by") or "15:10"), C.hm(cfg.get("broker_square_off") or "15:20")
    if fb >= sq:
        warns.append("flat_by %s is not before your broker's auto square-off %s: the broker will close it for you, with a fee"
                     % (C.fmt_hm(fb), C.fmt_hm(sq)))
    if not C.year_known(now.year):
        warns.append("NSE's %d holidays are not built in: add them to extra_holidays" % now.year)
    if position == "short":
        warns.append("short: an intraday short MUST be bought back today. If it is not, the exchange auction can cost far more than the stop")
    return errs, warns, info


def main(argv):
    p = argparse.ArgumentParser(prog="idt.py risk")
    p.add_argument("orders", nargs="?")
    p.add_argument("--now"), p.add_argument("--config")
    p.add_argument("--no-write", action="store_true"), p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    cfg = C.load_config(a.config)
    now = C.now_ist(a.now)
    doc = C.read_json(a.orders) if a.orders else C.tread("orders.json")
    if not doc or not doc.get("orders"):
        C.die("No orders to check. Run:  python idt.py size --write", 1)
    uni = C.load_universe()
    prices = C.tread("prices.json") or {}
    j = journal()
    seen, running = set(), {"loss": 0.0, "count": 0, "margin": 0.0}
    verdicts, results = {}, []
    for i, o in enumerate(doc["orders"], 1):
        errs, warns, info = check_order(o, i, cfg, now, uni, prices, j, seen, running)
        ok = not errs
        seen.add(((o.get("symbol") or "").upper(), o.get("side")))
        if ok and not info.get("exit"):
            running["loss"] += info.get("loss") or 0
            running["count"] += 1
            running["margin"] += info.get("margin") or 0
        fp = C.fingerprint(o)
        verdicts[fp] = {"verdict": "PASS" if ok else "BLOCK", "at": now.isoformat(), "date": now.date().isoformat(),
                        "symbol": o.get("symbol"), "errors": errs, "warnings": warns}
        results.append((i, o, ok, errs, warns, info))
    if not a.no_write:
        st = C.tread("state/risk.json") or {}
        st.update(verdicts)
        C.twrite("state/risk.json", st)
    if a.json:
        print(json.dumps([{"index": i, "symbol": o.get("symbol"), "pass": ok, "errors": e, "warnings": w}
                          for i, o, ok, e, w, _ in results], indent=2))
    else:
        for i, o, ok, errs, warns, info in results:
            kind = "exit" if info.get("exit") else "entry (%s)" % (o.get("position") or "long")
            print("%s  #%d %s %s %s shares, %s" % ("PASS " if ok else "BLOCK", i, o.get("side", "?").upper(), o.get("symbol"), o.get("qty"), kind))
            if info.get("entry") is not None and not info.get("exit"):
                print("          entry %.2f (%s), stop %s, target %s" % (info["entry"], info["src"], C.px(info.get("stop")), C.px(info.get("target"))))
                if info.get("loss") is not None:
                    print("          max loss %s incl. charges (limit %s)%s" % (C.inr(info["loss"]), C.inr(C.max_loss_per_trade(cfg) or 0, 0),
                          ", reward:risk %.2f after charges (min %s)" % (info["rr"], cfg.get("min_reward_risk")) if "rr" in info else ""))
                print("          today before this: %d of %s trades, %s of %s daily loss" % (
                    info.get("trades_before", 0), cfg.get("max_trades_per_day"), C.inr(info.get("used", 0)), C.inr(C.max_daily_loss(cfg) or 0, 0)))
            for e in errs:
                print("        - " + e)
            for w in warns:
                print("        ! " + w)
        n_ok = sum(1 for r in results if r[2])
        print("\n%d passed, %d blocked at %s IST. A PASS means the order fits your rules. It is not advice and not a yes."
              % (n_ok, len(results) - n_ok, now.strftime("%Y-%m-%d %H:%M")))
    return 0 if all(r[2] for r in results) else 1
