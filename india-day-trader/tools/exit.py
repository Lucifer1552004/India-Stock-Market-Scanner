"""india-exit: set the stop and the target BEFORE the entry. Long or short."""
import argparse
import datetime as dt
import json

import common as C


def make_plan(entry, cfg, stop_rule="or-mid", target_rule="2R", flat_by=None, bars=None, now=None):
    """entry: dict with symbol, side, price, trigger_time, or_high, or_low, date, setup."""
    side = entry.get("side", "long")
    if side not in ("long", "short"):
        return None, "The entry has no side yet (long or short). Pass --side."
    if side == "short" and not cfg.get("allow_short", True):
        return None, "Shorts are switched off in your config (allow_short: false)."
    e = float(entry["price"])
    tick = C.tick_for(e, cfg)
    sgn = 1 if side == "long" else -1
    hi, lo = entry.get("or_high"), entry.get("or_low")
    rule_text = ""
    if stop_rule == "or-mid":
        if hi is None or lo is None:
            return None, "An or-mid stop needs the opening range. Give --stop price:X or pct:X instead."
        raw = (hi + lo) / 2
        rule_text = "opening-range midpoint: (%.2f + %.2f) / 2 = %.3f" % (hi, lo, raw)
    elif stop_rule in ("or-far", "or-low", "or-high"):
        if hi is None or lo is None:
            return None, "This stop needs the opening range."
        raw = lo if side == "long" else hi
        rule_text = "the far side of the opening range (%s)" % ("range low" if side == "long" else "range high")
    elif stop_rule.startswith("price:"):
        raw = float(stop_rule.split(":", 1)[1])
        rule_text = "your price"
    elif stop_rule.startswith("pct:"):
        pct = float(stop_rule.split(":", 1)[1])
        raw = e * (1 - sgn * pct / 100)
        rule_text = "%.2f%% from the entry" % pct
    elif stop_rule.startswith("atr:"):
        k = float(stop_rule.split(":", 1)[1])
        if not bars:
            return None, "An ATR stop needs the session's bars (it fetches them unless --offline)."
        val, n = C.atr(bars, 14)
        if val is None:
            return None, "Not enough bars for an ATR yet."
        raw = e - sgn * k * val
        rule_text = "%.1f x ATR(%d bars) = %.1f x %.2f%s" % (k, n, k, val, "" if n >= 14 else ", only %d bars so far" % n)
    else:
        return None, "Unknown stop rule %r. Use or-mid, or-far, price:X, pct:X or atr:K." % stop_rule
    stop = C.round_tick(raw, tick, "down" if side == "long" else "up")
    if (side == "long" and stop >= e) or (side == "short" and stop <= e):
        return None, "The stop Rs %.2f is on the wrong side of the entry Rs %.2f for a %s." % (stop, e, side)
    risk = round(abs(e - stop), 2)
    if risk < e * 0.001:
        return None, ("The stop is only Rs %.2f away (%.3f%% of the price): too tight to survive the normal "
                      "spread and wiggle. Use a wider stop." % (risk, risk / e * 100))
    if target_rule.upper().endswith("R"):
        r_mult = float(target_rule[:-1])
        target = C.round_tick(e + sgn * r_mult * risk, tick, "nearest")
        t_text = "%sR (%s times the risk)" % (target_rule[:-1], target_rule[:-1])
    elif target_rule.startswith("price:"):
        target = float(target_rule.split(":", 1)[1])
        t_text = "your price"
    else:
        return None, "Unknown target rule %r. Use 2R, 1.5R or price:X." % target_rule
    if (side == "long" and target <= e) or (side == "short" and target >= e):
        return None, "The target Rs %.2f is on the wrong side of the entry." % target
    rr = round(abs(target - e) / risk, 2)
    fb = C.hm(flat_by or cfg.get("flat_by") or "15:10")
    sq = C.hm(cfg.get("broker_square_off") or "15:20")
    tt = entry.get("trigger_time")
    if tt and C.hm(tt) >= fb:
        return None, "The entry at %s is at or after your flat-by time %s. No new trade this late." % (tt, C.fmt_hm(fb))
    plan = {"symbol": entry["symbol"], "date": entry.get("date") or (now or C.now_ist()).date().isoformat(),
            "side": side, "setup": entry.get("setup", "orb"), "entry": e, "entry_time": tt,
            "entry_bar": entry.get("bar_start"), "stop": stop, "stop_rule": stop_rule, "stop_text": rule_text,
            "target": round(target, 2), "target_rule": target_rule, "target_text": t_text,
            "target_r": rr, "risk_per_share": risk, "risk_pct": round(risk / e * 100, 2), "reward_risk": rr,
            "flat_by": C.fmt_hm(fb), "broker_square_off": C.fmt_hm(sq), "tick": tick,
            "or_high": hi, "or_low": lo, "or_minutes": entry.get("or_minutes", 15),
            "interval": entry.get("interval", "5m")}
    return plan, None


def show(plan):
    s = plan
    side = "LONG (buy first)" if s["side"] == "long" else "SHORT (sell first, intraday only)"
    print("Exit plan: %s %s, %s, %s" % (s["symbol"], side, s["date"], "opening-range breakout" if s["setup"] == "orb" else s["setup"]))
    print("  Entry         Rs %.2f%s" % (s["entry"], " at %s IST" % s["entry_time"] if s.get("entry_time") else ""))
    print("  Stop          Rs %.2f  %s, rounded %s to the Rs %.2f tick" % (s["stop"], s["stop_text"],
                                                                        "down" if s["side"] == "long" else "up", s["tick"]))
    print("  Target        Rs %.2f  %s" % (s["target"], s["target_text"]))
    print("  Risk a share  Rs %.2f (%.2f%% of the entry)" % (s["risk_per_share"], s["risk_pct"]))
    print("  Reward:risk   %.2f (before charges)" % s["reward_risk"])
    print("  Flat by       %s IST, win or lose (your broker auto-squares MIS around %s)" % (s["flat_by"], s["broker_square_off"]))
    print("A stop is a plan, not a guarantee: a fast market or a circuit can fill past it.")


def main(argv):
    p = argparse.ArgumentParser(prog="idt.py exit")
    p.add_argument("mode", choices=["plan", "show"])
    p.add_argument("--from", dest="src")
    p.add_argument("--symbol"), p.add_argument("--side", choices=["long", "short"])
    p.add_argument("--entry", type=float), p.add_argument("--entry-time")
    p.add_argument("--or-high", type=float), p.add_argument("--or-low", type=float)
    p.add_argument("--setup", default=None)
    p.add_argument("--stop", default="or-mid"), p.add_argument("--target", default="2R")
    p.add_argument("--flat-by"), p.add_argument("--date")
    p.add_argument("--now"), p.add_argument("--offline"), p.add_argument("--config")
    p.add_argument("--write", action="store_true"), p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    cfg = C.load_config(a.config)
    if a.mode == "show":
        plan = C.tread("plan.json")
        if not plan:
            C.die("No trader/plan.json yet.", 1)
        print(json.dumps(plan, indent=2)) if a.json else show(plan)
        return 0
    now = C.now_ist(a.now)
    entry = C.read_json(a.src) if a.src else (None if a.symbol else C.tread("entry.json"))
    if entry is None:
        if not (a.symbol and a.entry):
            C.die("No trader/entry.json. Run the entry timer, or pass --symbol X --entry PRICE --side long|short.", 1)
        entry = {"symbol": C.plain(a.symbol), "status": "TRIGGERED"}
    if a.symbol:
        entry["symbol"] = C.plain(a.symbol)
    if a.entry is not None:
        entry["price"] = a.entry
        entry["status"] = "TRIGGERED"
    for k, v in (("side", a.side), ("or_high", a.or_high), ("or_low", a.or_low),
                 ("trigger_time", a.entry_time), ("setup", a.setup), ("date", a.date)):
        if v is not None:
            entry[k] = v
    if entry.get("status") != "TRIGGERED" or entry.get("price") is None:
        C.die("The entry has not triggered yet. Plan ahead with --entry PRICE --side long|short.", 1)
    if not entry.get("side") or entry.get("side") == "both":
        C.die("Say which side: --side long or --side short.", 1)
    if not entry.get("setup"):
        entry["setup"] = "orb" if entry.get("or_high") else "level"
    if entry["setup"] != "orb" and a.stop == "or-mid" and not entry.get("or_high"):
        C.die("A level setup has no opening range to lean on: give a stop, e.g. --stop price:1345 or --stop pct:1", 1)
    bars = None
    if a.stop.startswith("atr:"):
        ch = C.chart(entry["symbol"], "1d", "5m", offline=a.offline)
        day = dt.date.fromisoformat(entry.get("date") or now.date().isoformat())
        bars = C.day_bars(ch["bars"], day, 5)
        if entry.get("bar_start"):
            bars = [b for b in bars if C.fmt_hm(b["t"].time()) <= entry["bar_start"]]
    plan, err = make_plan(entry, cfg, a.stop, a.target, a.flat_by, bars, now)
    if err:
        C.die("REFUSED: " + err, 1)
    if a.json:
        print(json.dumps(plan, indent=2))
    else:
        show(plan)
    if a.write:
        C.twrite("plan.json", plan)
        if not a.json:
            print("Wrote %s. Next: python idt.py timemachine run   then   python idt.py size" % C.path("plan.json"))
    return 0
