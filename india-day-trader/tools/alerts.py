"""india-alerts: rings once when a price, a stop, a target or a time hits. Also: the NSE clock and quotes."""
import argparse
import datetime as dt
import json

import common as C


def quote(symbols, offline=None, now=None):
    now = now or C.now_ist()
    data, failed = C.spark(symbols, "5d", "1d", offline=offline)
    out = {}
    for s in symbols:
        d = data.get(C.plain(s))
        if not d:
            continue
        m = d["meta"]
        closes, ts = d["closes"], d["ts"]
        price = m.get("regularMarketPrice") or (closes[-1] if closes else None)
        t = C.from_ts(m["regularMarketTime"]) if m.get("regularMarketTime") else (ts[-1] if ts else None)
        prev = None
        if len(closes) >= 2:
            prev = closes[-2] if ts[-1].date() == now.date() else closes[-1]
        out[C.plain(s)] = {"price": price, "prev_close": prev, "as_of": t.isoformat() if t else None,
                           "day_high": m.get("regularMarketDayHigh"), "day_low": m.get("regularMarketDayLow")}
    return out, failed


def load_rules():
    return C.tread("alerts.json") or {"rules": []}


def save_rules(r):
    C.twrite("alerts.json", r)


def add_rule(rules, rule):
    rules["rules"] = [x for x in rules["rules"] if x["id"] != rule["id"]] + [rule]
    return rule


def describe(r):
    t = r["type"]
    if t in ("above", "target", "below", "stop"):
        return "%s %s %s Rs %.2f" % (r["symbol"], t, "at or above" if t in ("above", "target") else "at or below", r["price"])
    if t == "pct_move":
        return "%s moves %s%% from the previous close" % (r["symbol"], r["pct"])
    if t == "time":
        return "%s IST: %s" % (r["at"], r.get("label", "time"))
    if t == "opening_bell":
        return "NSE opening bell 09:15 IST"
    if t == "pre_open":
        return "NSE pre-open 09:00 IST"
    return t


def cmd_add(a, cfg, now):
    rules = load_rules()
    added = []
    day = now.date().isoformat()
    if a.from_plan:
        plan = C.tread("plan.json")
        if not plan:
            C.die("No trader/plan.json.", 1)
        s, d = plan["symbol"], plan["date"]
        long_ = plan["side"] == "long"
        added.append(add_rule(rules, {"id": "%s-plan-stop" % s.lower(), "symbol": s, "type": "stop" if long_ else "above",
                                      "price": plan["stop"], "date": d, "label": "STOP"}))
        added.append(add_rule(rules, {"id": "%s-plan-target" % s.lower(), "symbol": s, "type": "target" if long_ else "below",
                                      "price": plan["target"], "date": d, "label": "TARGET"}))
        added.append(add_rule(rules, {"id": "%s-flat-by" % s.lower(), "type": "time", "at": plan.get("flat_by") or cfg["flat_by"],
                                      "date": d, "symbol": s, "label": "flat by: close %s now" % s}))
    if a.opening_bell:
        added.append(add_rule(rules, {"id": "opening-bell", "type": "opening_bell"}))
    if a.pre_open:
        added.append(add_rule(rules, {"id": "pre-open", "type": "pre_open"}))
    for kind in ("above", "below", "stop", "target"):
        v = getattr(a, kind)
        if v is not None:
            if not a.symbol:
                C.die("Give --symbol.", 1)
            s = C.plain(a.symbol)
            added.append(add_rule(rules, {"id": "%s-%s-%s" % (s.lower(), kind, v), "symbol": s, "type": kind, "price": v,
                                          "date": day if kind in ("stop", "target") else None}))
    if a.pct is not None:
        s = C.plain(a.symbol)
        added.append(add_rule(rules, {"id": "%s-pct-%s" % (s.lower(), a.pct), "symbol": s, "type": "pct_move", "pct": a.pct}))
    if a.at:
        added.append(add_rule(rules, {"id": "time-%s" % a.at.replace(":", ""), "type": "time", "at": a.at,
                                      "label": a.label or "time"}))
    if not added:
        C.die("Nothing to add. See: python idt.py alerts --help", 1)
    save_rules(rules)
    for r in added:
        print("Alert set: %s%s" % (describe(r), " (on %s only)" % r["date"] if r.get("date") else ""))
    return 0


def cmd_check(a, cfg, now):
    rules = load_rules()["rules"]
    state = C.tread("state/alerts.json") or {}
    day = now.date().isoformat()
    phase, text = C.market_phase(now, cfg)
    todays = [r for r in rules if not r.get("date") or r["date"] == day]
    syms = sorted({r["symbol"] for r in todays if r.get("symbol") and r["type"] not in ("time",)})
    quotes = {}
    if syms and phase in ("open", "post-close", "pre-open"):
        quotes, failed = quote(syms, a.offline, now)
        if failed:
            print("No quote for: %s" % ", ".join(failed))
    rang = []
    for r in todays:
        key = r["id"]
        last = state.get(key)
        t = r["type"]
        hit, msg = False, ""
        if t in ("time", "opening_bell", "pre_open"):
            if last == day or phase in ("weekend", "holiday"):
                continue
            at = C.hm(r.get("at") or ("09:15" if t == "opening_bell" else "09:00"))
            if now.time() >= at and now.time() < C.POST_CLOSE_END:
                hit = True
                msg = "it is %s IST (set for %s). %s" % (C.fmt_hm(now.time()), C.fmt_hm(at), r.get("label", describe(r)))
                if r.get("symbol") and "flat" in r.get("label", ""):
                    msg += (". If %s is still open, close it: python idt.py slip flatten --symbol %s, then risk, then place it in your app."
                            % (r["symbol"], r["symbol"]))
        else:
            q = quotes.get(r["symbol"])
            if not q or q.get("price") is None:
                continue
            p = q["price"]
            if t in ("above", "target"):
                hit = p >= r["price"]
            elif t in ("below", "stop"):
                hit = p <= r["price"]
            elif t == "pct_move" and q.get("prev_close"):
                ch = (p / q["prev_close"] - 1) * 100
                hit = abs(ch) >= abs(r["pct"]) and (r.get("direction") in (None, "up" if ch > 0 else "down"))
            if hit and last == day:
                continue
            if hit:
                msg = "%s Rs %.2f (quote %s IST): %s" % (r["symbol"], p, (q.get("as_of") or "")[11:16], describe(r))
                if t in ("stop", "target") or r.get("label") in ("STOP", "TARGET"):
                    msg += ". Check your broker app: did your stop-loss order fill? Record it: python idt.py slip exit --symbol %s --price <fill> --reason %s" % (
                        r["symbol"], "stop" if r.get("label") == "STOP" or t == "stop" else "target")
        if hit:
            state[key] = day
            rang.append("ALERT " + (r.get("label") + ": " if r.get("label") else "") + msg)
    if not a.dry_run:
        C.twrite("state/alerts.json", state)
    print(text)
    if rang:
        for line in rang:
            print(line)
        return 0
    qs = ", ".join("%s Rs %.2f" % (s, quotes[s]["price"]) for s in syms if s in quotes)
    print("Nothing hit. %d rule(s) watched today%s. Quotes are delayed, not live." % (len(todays), ", " + qs if qs else ""))
    return 1


def cmd_quote(a, cfg, now):
    syms = [C.plain(s) for s in a.symbols]
    if a.plan:
        plan = C.tread("plan.json")
        if plan:
            syms.append(plan["symbol"])
    syms = list(dict.fromkeys(syms))
    if not syms:
        C.die("Which stocks? python idt.py alerts quote RELIANCE TCS", 1)
    qs, failed = quote(syms, a.offline, now)
    uni = C.load_universe()
    for s in syms:
        q = qs.get(s)
        if not q:
            print("%-12s no quote" % s)
            continue
        band = C.band_pct((uni.get(s) or {}).get("band"))
        circ = ""
        if band and q.get("prev_close"):
            circ = "  circuit %.2f to %.2f (%g%%)" % (q["prev_close"] * (1 - band / 100), q["prev_close"] * (1 + band / 100), band)
        ch = (q["price"] / q["prev_close"] - 1) * 100 if q.get("prev_close") else 0
        print("%-12s Rs %10.2f  %+.2f%% vs prev close %s  at %s IST%s" % (
            s, q["price"], ch, C.px(q.get("prev_close")), (q.get("as_of") or "")[11:16], circ))
    print("(%s)" % C.DATA_NOTE)
    if a.write:
        p = C.tread("prices.json") or {"prices": {}}
        p["prices"].update(qs)
        p["as_of"] = now.isoformat()
        C.twrite("prices.json", p)
        print("Wrote %s" % C.path("prices.json"))
    return 0


def main(argv):
    p = argparse.ArgumentParser(prog="idt.py alerts")
    p.add_argument("mode", choices=["clock", "add", "check", "quote", "list", "reset"])
    p.add_argument("symbols", nargs="*")
    p.add_argument("--from-plan", action="store_true"), p.add_argument("--opening-bell", action="store_true")
    p.add_argument("--pre-open", action="store_true")
    p.add_argument("--symbol"), p.add_argument("--above", type=float), p.add_argument("--below", type=float)
    p.add_argument("--stop", type=float), p.add_argument("--target", type=float), p.add_argument("--pct", type=float)
    p.add_argument("--at"), p.add_argument("--label")
    p.add_argument("--plan", action="store_true", help="quote: include the plan's stock")
    p.add_argument("--now"), p.add_argument("--offline"), p.add_argument("--config")
    p.add_argument("--write", action="store_true"), p.add_argument("--dry-run", action="store_true")
    a = p.parse_args(argv)
    cfg = C.load_config(a.config)
    now = C.now_ist(a.now)
    if a.mode == "clock":
        phase, text = C.market_phase(now, cfg)
        print("%s  %s" % (now.strftime("%a %d %b %Y %H:%M IST"), text))
        if phase == "open":
            print("No new entries after %s, flat by %s, broker square-off around %s (your config)." % (
                cfg["no_entries_after"], cfg["flat_by"], cfg["broker_square_off"]))
        return 0 if phase == "open" else 1
    if a.mode == "list":
        for r in load_rules()["rules"]:
            print("%-28s %s%s" % (r["id"], describe(r), " (%s)" % r["date"] if r.get("date") else ""))
        return 0
    if a.mode == "reset":
        st = C.tread("state/alerts.json") or {}
        for s in a.symbols:
            st.pop(s, None)
        C.twrite("state/alerts.json", st)
        print("Re-armed: %s" % ", ".join(a.symbols))
        return 0
    return {"add": cmd_add, "check": cmd_check, "quote": cmd_quote}[a.mode](a, cfg, now)
