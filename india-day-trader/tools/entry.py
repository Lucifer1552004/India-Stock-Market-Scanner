"""india-entry: watch a setup bar by bar and say the moment it triggers (long or short)."""
import argparse
import datetime as dt
import json
import time

import common as C


def evaluate(bars, now, cfg, setup="orb", side="auto", level=None, minutes=5, or_minutes=15,
             min_volume_x=None):
    """Return a result dict with status NOT_OPEN / CLOSED / FORMING / WAITING / TRIGGERED / EXPIRED / NO_DATA."""
    day = now.date()
    phase, text = C.market_phase(now, cfg)
    res = {"date": day.isoformat(), "setup": setup, "interval": "%dm" % minutes, "or_minutes": or_minutes,
           "checked_at": now.strftime("%Y-%m-%d %H:%M IST")}
    if phase in ("weekend", "holiday", "muhurat"):
        res.update(status="CLOSED", text=text)
        return res
    if phase in ("before", "pre-open"):
        res.update(status="NOT_OPEN", text=text)
        return res
    allow_short = cfg.get("allow_short", True)
    if side == "auto":
        side = "both" if allow_short else "long"
    if side in ("short", "both") and not allow_short:
        res.update(status="NO_DATA", text="Shorts are switched off in your config (allow_short: false).")
        return res
    db = C.day_bars(bars, day, minutes, now)
    if not db:
        res.update(status="NO_DATA", text="No closed bars for %s yet (%s)." % (day, C.DATA_NOTE))
        return res
    before = C.hm(cfg.get("no_entries_before") or "09:15")
    after = C.hm(cfg.get("no_entries_after") or "15:30")
    rng = C.opening_range(db, or_minutes, minutes)
    if setup == "orb":
        if not rng or rng["end"] > now.time() or rng["bars"] < rng["expected"]:
            res.update(status="FORMING", text="The %d-minute opening range (09:15-%s) is still forming."
                       % (or_minutes, C.fmt_hm(rng["end"] if rng else C.OPEN)))
            return res
        res.update(or_high=round(rng["high"], 2), or_low=round(rng["low"], 2))
        hi_level, lo_level = rng["high"], rng["low"]
        start = rng["end"]
    else:
        if level is None:
            res.update(status="NO_DATA", text="A level setup needs --level PRICE.")
            return res
        if side == "both":
            side = "long" if db[-1]["c"] < level else "short"
        hi_level = lo_level = float(level)
        start = C.OPEN
        if rng:
            res.update(or_high=round(rng["high"], 2), or_low=round(rng["low"], 2))
    res["side"] = side
    res["level_high"] = round(hi_level, 2)
    res["level_low"] = round(lo_level, 2)
    vol_ref = rng["volume_avg"] if rng else None
    for i, b in enumerate(db):
        if b["t"].time() < start:
            continue
        close_t = C.bar_close_time(b, minutes)
        if close_t.time() < before:
            continue
        if close_t.time() > after:
            break
        hit = None
        if side in ("long", "both") and b["c"] > hi_level:
            hit = "long"
        elif side in ("short", "both") and b["c"] < lo_level:
            hit = "short"
        if not hit:
            continue
        vx = (b["v"] / vol_ref) if vol_ref else None
        if min_volume_x and (vx is None or vx < min_volume_x):
            continue
        lvl = hi_level if hit == "long" else lo_level
        res.update(status="TRIGGERED", side=hit, price=round(b["c"], 2), level=round(lvl, 2),
                   trigger_time=C.fmt_hm(close_t.time()), bar_start=C.fmt_hm(b["t"].time()),
                   bar_index=db.index(b), volume_x=round(vx, 2) if vx else None,
                   beyond_pct=round((b["c"] / lvl - 1) * 100, 2),
                   age_bars=len(db) - 1 - db.index(b))
        res["text"] = ("TRIGGERED %s IST at Rs %.2f: the %s bar closed %s %s Rs %.2f (%+.2f%%)." %
                       (res["trigger_time"], b["c"], res["bar_start"], "above" if hit == "long" else "below",
                        "the range high" if setup == "orb" and hit == "long" else
                        "the range low" if setup == "orb" else "your level", lvl, res["beyond_pct"]))
        return res
    last = db[-1]
    if now.time() > after:
        res.update(status="EXPIRED", text="No trigger by %s IST (no_entries_after). The setup has expired for today."
                   % C.fmt_hm(after))
        return res
    parts = []
    if side in ("long", "both"):
        parts.append("Rs %.2f under the high Rs %.2f (%.2f%%)" % (hi_level - last["c"], hi_level, (last["c"] / hi_level - 1) * 100))
    if side in ("short", "both"):
        parts.append("Rs %.2f above the low Rs %.2f (%+.2f%%)" % (last["c"] - lo_level, lo_level, (last["c"] / lo_level - 1) * 100))
    res.update(status="WAITING", last_close=round(last["c"], 2), last_bar=C.fmt_hm(last["t"].time()),
               text="WAITING  last close Rs %.2f (%s bar): %s." % (last["c"], C.fmt_hm(last["t"].time()), "; ".join(parts)))
    nb = C.bar_close_time(last, minutes) + dt.timedelta(minutes=minutes)
    res["next_bar_close"] = C.fmt_hm(nb.time())
    return res


def run_check(sym, a, cfg, now=None, write=False):
    now = now or C.now_ist(a.now)
    minutes = C.interval_min(a.interval)
    ch = C.chart(sym, "1d" if not a.offline else "60d", a.interval, offline=a.offline)
    r = evaluate(ch["bars"], now, cfg, a.setup, a.side, a.level, minutes, a.or_minutes, a.min_volume_x)
    r["symbol"] = C.plain(sym)
    if write and r["status"] in ("TRIGGERED", "WAITING"):
        C.twrite("entry.json", r)
    return r


def show(r, a):
    if a.json:
        print(json.dumps(r, indent=2))
        return
    head = "%s  %s  %s on %s bars (%s)" % (r.get("symbol"), r.get("checked_at"),
                                          "opening-range breakout (%d-min range)" % r["or_minutes"] if r["setup"] == "orb" else "level",
                                          r["interval"], C.DATA_NOTE)
    print(head)
    if "or_high" in r:
        print("Opening range 09:15-%s: high Rs %.2f, low Rs %.2f." % (
            C.fmt_hm((dt.datetime(2000, 1, 1, 9, 15) + dt.timedelta(minutes=r["or_minutes"])).time()), r["or_high"], r["or_low"]))
    print(r["text"])
    if r["status"] == "TRIGGERED":
        if r.get("age_bars", 0) > 1:
            print("Note: this trigger is %d bars old. A late entry is a different trade: the price has moved on." % r["age_bars"])
        print("If you take it, this is the %s entry. Nothing was placed." % ("BUY" if r["side"] == "long" else "SHORT-SELL (intraday only)"))
        print("Next: set the stop and target BEFORE you enter:  python idt.py exit plan --write")


def main(argv):
    p = argparse.ArgumentParser(prog="idt.py entry")
    p.add_argument("mode", choices=["check", "watch", "watchlist"])
    p.add_argument("symbol", nargs="?")
    p.add_argument("--setup", choices=["orb", "level"], default="orb")
    p.add_argument("--side", choices=["auto", "long", "short", "both"], default="auto")
    p.add_argument("--level", type=float)
    p.add_argument("--interval", choices=["5m", "1m"], default="5m")
    p.add_argument("--or-minutes", type=int, default=15)
    p.add_argument("--min-volume-x", type=float)
    p.add_argument("--until"), p.add_argument("--every", type=int, default=0)
    p.add_argument("--now"), p.add_argument("--offline"), p.add_argument("--config")
    p.add_argument("--write", action="store_true"), p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    cfg = C.load_config(a.config)
    if a.mode == "watchlist":
        w = C.tread("watchlist.json") or {}
        syms = list(dict.fromkeys(h["symbol"] for h in w.get("hits", [])))
        if not syms:
            C.die("trader/watchlist.json has no hits. Run the scanner first.", 1)
        for s in syms:
            try:
                r = run_check(s, a, cfg)
            except C.FetchError as e:
                print("%-12s no data (%s)" % (s, e))
                continue
            print("%-12s %-9s %s" % (s, r["status"], r["text"]))
        return 0
    if not a.symbol:
        C.die("Give a symbol, e.g.  python idt.py entry check RELIANCE")
    if a.mode == "check":
        try:
            r = run_check(a.symbol, a, cfg, write=a.write)
        except C.FetchError as e:
            C.die("No data for %s: %s" % (a.symbol, e), 1)
        show(r, a)
        return 0 if r["status"] == "TRIGGERED" else 1
    # watch: bar by bar until triggered or expired
    minutes = C.interval_min(a.interval)
    until = C.hm(a.until or cfg.get("no_entries_after") or "15:30")
    simulated = bool(a.now or a.offline)
    now = C.now_ist(a.now)
    seen = None
    while True:
        try:
            r = run_check(a.symbol, a, cfg, now=now)
        except C.FetchError as e:
            print("%s  no data (%s), retrying" % (C.fmt_hm(now.time()), e))
            r = {"status": "NO_DATA"}
        key = (r.get("status"), r.get("last_bar"))
        if key != seen:
            print("%s  %s" % (C.fmt_hm(now.time()), r.get("text", r["status"])))
            seen = key
        if r["status"] == "TRIGGERED":
            r["symbol"] = C.plain(a.symbol)
            C.twrite("entry.json", r)
            print("Wrote %s. Nothing was placed." % C.path("entry.json"))
            return 0
        if r["status"] in ("EXPIRED", "CLOSED") or now.time() > until:
            return 1
        if simulated:
            now = now + dt.timedelta(minutes=minutes)
            now = now.replace(second=0)
            if now.time() >= C.CLOSE:
                return 1
            continue
        wait = a.every or 0
        if not wait:
            nxt = now.replace(second=0, microsecond=0)
            m = (nxt.minute // minutes + 1) * minutes
            nxt = nxt.replace(minute=0) + dt.timedelta(minutes=m, seconds=20)
            wait = max(10, (nxt - now).total_seconds())
        time.sleep(wait)
        now = C.now_ist()
