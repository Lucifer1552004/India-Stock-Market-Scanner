"""india-scanner: NSE universe, pre-market daily scan, opening-range breakout scan, market context."""
import argparse
import csv
import datetime as dt
import io
import json
import os
import sys

import common as C

EQUITY_L = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"
SEC_LIST = "https://nsearchives.nseindia.com/content/equities/sec_list.csv"
INDICES = [("^NSEI", "Nifty 50"), ("^NSEBANK", "Bank Nifty"), ("^INDIAVIX", "India VIX")]


# --------------------------------------------------------------------------
def build_universe(offline=None):
    if offline:
        eq = C.read_text(os.path.join(offline, "EQUITY_L.csv"))
        sl = C.read_text(os.path.join(offline, "sec_list.csv"))
    else:
        eq = C.http_get(EQUITY_L).decode("utf-8", "replace")
        try:
            sl = C.http_get(SEC_LIST).decode("utf-8", "replace")
        except C.FetchError:
            sl = ""
    bands = {}
    for row in csv.DictReader(io.StringIO(sl)):
        row = {k.strip(): (v or "").strip() for k, v in row.items() if k}
        bands[row.get("Symbol")] = row.get("Band") or "?"
    rows, skipped = [], {}
    for row in csv.DictReader(io.StringIO(eq)):
        row = {k.strip(): (v or "").strip() for k, v in row.items() if k}
        sym, series = row.get("SYMBOL"), row.get("SERIES")
        if not sym:
            continue
        if series != "EQ":
            skipped[series] = skipped.get(series, 0) + 1
            continue
        rows.append((sym, row.get("NAME OF COMPANY", ""), series, bands.get(sym, "?")))
    return rows, skipped


def cmd_universe(a, cfg):
    rows, skipped = build_universe(a.offline)
    if not rows:
        C.die("Could not read NSE's equity list.", 1)
    if not a.no_write:
        os.makedirs(C.home(), exist_ok=True)
        with open(C.path("universe.txt"), "w", encoding="utf-8") as f:
            f.write("# SYMBOL|Name|Series|Price band %% (No Band = F&O stock). Built %s from NSE EQUITY_L.csv + sec_list.csv\n"
                    % C.now_ist(a.now).strftime("%Y-%m-%d %H:%M IST"))
            for r in rows:
                f.write("|".join(r) + "\n")
    bandc = {}
    for r in rows:
        bandc[r[3]] = bandc.get(r[3], 0) + 1
    print("NSE universe: %d EQ-series stocks (intraday allowed)." % len(rows))
    print("Left out: %s (BE/BZ are trade-for-trade: delivery only, no intraday)." %
          ", ".join("%s %d" % kv for kv in sorted(skipped.items())) if skipped else "Left out: none.")
    print("Price bands: " + ", ".join("%s: %d" % (k if k in ("No Band", "?") else k + "%", v)
                                      for k, v in sorted(bandc.items(), key=lambda kv: -kv[1])))
    if not a.no_write:
        print("Wrote %s" % C.path("universe.txt"))
    return 0


# --------------------------------------------------------------------------
def symbols_from(a):
    if a.symbols:
        return [C.plain(s) for s in a.symbols.replace(" ", ",").split(",") if s.strip()]
    if a.watchlist:
        w = C.read_json(a.watchlist) or {}
        return [h["symbol"] for h in w.get("hits", [])]
    u = C.load_universe()
    if not u:
        C.die("No universe yet. Run:  python idt.py scan universe   (or pass --symbols RELIANCE,TCS)", 1)
    return list(u.keys())


def daily_setups(closes):
    hits = []
    if len(closes) < 22:
        return hits
    last, prev = closes[-1], closes[-2]
    prior20 = closes[-21:-1]
    if last > max(prior20):
        hits.append(("breakout_20d", "long", "closed above every close of the 20 sessions before"))
    if last < min(prior20):
        hits.append(("breakdown_20d", "short", "closed below every close of the 20 sessions before"))
    if len(closes) >= 16:
        pole_start, pole_end = closes[-16], closes[-6]
        last5 = closes[-5:]
        tight = (max(last5) - min(last5)) / min(last5) <= 0.05
        if pole_end > pole_start * 1.10 and tight:
            hits.append(("bull_flag", "long", "up >10%% over 10 sessions, then 5 closes inside 5%%"))
        if pole_end < pole_start * 0.90 and tight:
            hits.append(("bear_flag", "short", "down >10%% over 10 sessions, then 5 closes inside 5%%"))
    ma_now = sum(closes[-20:]) / 20
    ma_prev = sum(closes[-21:-1]) / 20
    if prev < ma_prev and last > ma_now:
        hits.append(("reclaim_ma20", "long", "back above its 20-day average"))
    if prev > ma_prev and last < ma_now:
        hits.append(("lost_ma20", "short", "fell below its 20-day average"))
    r_now, r_prev = C.rsi(closes), C.rsi(closes[:-1])
    if r_now is not None:
        if r_now < 30:
            hits.append(("oversold", "long", "RSI 14 at %.1f (under 30)" % r_now))
        if r_now > 70:
            hits.append(("overbought", "short", "RSI 14 at %.1f (over 70)" % r_now))
        if r_prev is not None and r_prev < 30 and last > prev:
            hits.append(("oversold_bounce", "long", "RSI was under 30 and today closed up"))
    return hits


def context_lines(offline=None, now=None):
    lines = []
    try:
        data, _ = C.spark([s for s, _ in INDICES], "5d", "1d", offline=offline)
    except Exception:
        data = {}
    for sym, name in INDICES:
        d = data.get(C.plain(sym))
        if not d:
            continue
        m = d["meta"]
        closes = d["closes"]
        if len(closes) < 2:
            continue
        p, pc = m.get("regularMarketPrice") or closes[-1], closes[-2]
        if p and pc:
            lines.append("%-10s %10.2f  %+.2f%%" % (name, p, (p / pc - 1) * 100))
    return lines


def cmd_daily(a, cfg):
    now = C.now_ist(a.now)
    syms = symbols_from(a)
    if a.limit:
        syms = syms[: a.limit]
    uni = C.load_universe()
    min_price = cfg["min_price"] if a.min_price is None else a.min_price
    min_turn = cfg["min_turnover_cr"] if a.min_turnover is None else a.min_turnover
    avoid = set(str(b) for b in cfg.get("avoid_bands") or [])
    prog = None
    if not a.json and len(syms) > 100:
        prog = lambda i, n: (sys.stdout.write("\r  fetched %d of %d" % (i, n)), sys.stdout.flush())
    data, failed = C.spark(syms, "3mo", "1d", offline=a.offline.split(",") if a.offline else None, progress=prog)
    if prog:
        print()
    liquid, hits = 0, []
    for s in syms:
        d = data.get(s)
        if not d or len(d["closes"]) < 22:
            continue
        closes, ts = d["closes"], d["ts"]
        # During the session today's daily bar is still forming: leave it out.
        if ts and ts[-1].date() == now.date() and now.time() < C.CLOSE:
            closes = closes[:-1]
        m = d["meta"]
        price = closes[-1]
        vol = m.get("regularMarketVolume") or 0
        turnover_cr = price * vol / 1e7
        band = (uni.get(s) or {}).get("band", "?")
        if price < min_price or turnover_cr < min_turn or band in avoid:
            continue
        liquid += 1
        for setup, side, why in daily_setups(closes):
            if side == "short" and not cfg.get("allow_short", True):
                continue
            hits.append({"symbol": s, "setup": setup, "side": side, "close": round(price, 2),
                         "turnover_cr": round(turnover_cr, 1), "band": band, "why": why})
    hits.sort(key=lambda h: -h["turnover_cr"])
    out = {"mode": "daily", "as_of": now.strftime("%Y-%m-%d %H:%M IST"), "universe": len(syms),
           "fetched": len(data), "failed": len(failed), "liquid": liquid, "hits": hits}
    if a.json:
        print(json.dumps(out, indent=2, default=str))
    else:
        for l in ([] if a.offline else context_lines()):
            print(l)
        print("Daily scan %s: %d symbols, %d charts back (%d failed), %d liquid "
              "(price >= Rs %s, turnover >= Rs %s cr, bands %s avoided)." %
              (out["as_of"], len(syms), len(data), len(failed), liquid, min_price, min_turn,
               "/".join(sorted(avoid)) + "%" if avoid else "none"))
        if not hits:
            print("No setups matched.")
        by = {}
        for h in hits:
            by.setdefault(h["setup"], []).append(h)
        for setup, hs in by.items():
            print("\n%s (%s, %d): " % (setup, hs[0]["side"], len(hs)) +
                  ", ".join("%s %.2f" % (h["symbol"], h["close"]) for h in hs[: a.show]) +
                  (" ..." if len(hs) > a.show else ""))
        print("\nA scan lists charts that matched a rule. It is not a list of stocks to buy or sell.")
    if not a.no_write and hits:
        C.twrite("watchlist.json", out)
        if not a.json:
            print("Wrote %s" % C.path("watchlist.json"))
    return 0 if hits else 1


# --------------------------------------------------------------------------
def orb_check(bars, now, or_minutes, cutoff, allow_short=True):
    """First 5-minute bar after the range that CLOSES beyond it. Returns dict or None."""
    day = now.date()
    db = C.day_bars(bars, day, 5, now)
    rng = C.opening_range(db, or_minutes, 5)
    if not rng or rng["bars"] < rng["expected"]:
        return None
    after = [b for b in db if b["t"].time() >= rng["end"]]
    for b in after:
        close_t = C.bar_close_time(b, 5)
        if close_t.time() > cutoff:
            break
        if b["c"] > rng["high"]:
            return {"side": "long", "time": close_t, "price": b["c"], "or_high": rng["high"],
                    "or_low": rng["low"], "over_pct": (b["c"] / rng["high"] - 1) * 100}
        if allow_short and b["c"] < rng["low"]:
            return {"side": "short", "time": close_t, "price": b["c"], "or_high": rng["high"],
                    "or_low": rng["low"], "over_pct": (b["c"] / rng["low"] - 1) * 100}
    return None


def cmd_orb(a, cfg):
    now = C.now_ist(a.now)
    phase, text = C.market_phase(now, cfg)
    or_end = (dt.datetime.combine(now.date(), C.OPEN) + dt.timedelta(minutes=a.or_minutes + 5)).time()
    if phase != "open" and not (phase == "post-close" and a.now):
        C.die(text, 1)
    if now.time() < or_end:
        C.die("Too early: the %d-minute opening range ends %s and the first bar after it closes %s IST."
              % (a.or_minutes, C.fmt_hm((dt.datetime.combine(now.date(), C.OPEN) + dt.timedelta(minutes=a.or_minutes)).time()),
                 C.fmt_hm(or_end)), 1)
    cutoff = C.hm(cfg.get("no_entries_after") or "15:30")
    if now.time() > cutoff and not a.now:
        C.die("After %s IST (no_entries_after): an opening-range setup has expired for today." % C.fmt_hm(cutoff), 1)
    syms = symbols_from(a)
    if a.limit:
        syms = syms[: a.limit]
    allow_short = cfg.get("allow_short", True)
    uni = C.load_universe()
    avoid = set(str(b) for b in cfg.get("avoid_bands") or [])
    syms = [s for s in syms if (uni.get(s) or {}).get("band", "?") not in avoid]
    min_price = cfg["min_price"] if a.min_price is None else a.min_price
    # Stage 1: spark closes for everyone (or saved charts offline)
    candidates = []
    usable = 0
    k = max(1, a.or_minutes // 5)
    if a.offline and os.path.isdir(a.offline):
        charts = {}
        for s in syms:
            try:
                charts[s] = C.chart(s, offline=a.offline)
            except C.FetchError:
                pass
        stage = {}
        for s, ch in charts.items():
            db = C.day_bars(ch["bars"], now.date(), 5, now)
            stage[s] = ([b["t"] for b in db], [b["c"] for b in db], ch["meta"], sum(b["v"] for b in db))
    else:
        data, _ = C.spark(syms, "1d", "5m", offline=a.offline)
        charts = {}
        stage = {}
        for s, d in data.items():
            pairs = [(t, c) for t, c in zip(d["ts"], d["closes"]) if t.date() == now.date()
                     and C.on_grid(t, 5) and t + dt.timedelta(minutes=5) <= now and t.time() < C.CLOSE]
            stage[s] = ([p[0] for p in pairs], [p[1] for p in pairs], d["meta"], d["meta"].get("regularMarketVolume") or 0)
    for s, (ts, cl, meta, vol) in stage.items():
        if len(ts) < k + 1:
            continue
        expected = int(((min(now, dt.datetime.combine(now.date(), C.CLOSE, C.IST)) -
                         dt.datetime.combine(now.date(), C.OPEN, C.IST)).total_seconds() // 300))
        if len(ts) < expected:
            continue  # a missing bar: halt, circuit freeze or a thin stock
        if cl[-1] < min_price:
            continue
        usable += 1
        rh, rl = max(cl[:k]), min(cl[:k])
        later = cl[k:]
        if any(c >= rh for c in later) or (allow_short and any(c <= rl for c in later)):
            candidates.append((s, cl[-1] * vol))
    candidates.sort(key=lambda x: -x[1])
    skipped = 0
    if a.max_confirm and len(candidates) > a.max_confirm:
        skipped = len(candidates) - a.max_confirm
        candidates = candidates[: a.max_confirm]
    hits = []
    for s, _ in candidates:
        try:
            ch = charts.get(s) or C.chart(s, "1d", "5m")
        except C.FetchError:
            continue
        r = orb_check(ch["bars"], now, a.or_minutes, cutoff, allow_short)
        if r:
            hits.append({"symbol": s, "setup": "orb", "side": r["side"], "time": C.fmt_hm(r["time"].time()),
                         "price": round(r["price"], 2), "or_high": round(r["or_high"], 2),
                         "or_low": round(r["or_low"], 2), "over_pct": round(r["over_pct"], 2),
                         "band": (uni.get(s) or {}).get("band", "?")})
    hits.sort(key=lambda h: h["time"])
    out = {"mode": "orb", "as_of": now.strftime("%Y-%m-%d %H:%M IST"), "or_minutes": a.or_minutes,
           "universe": len(syms), "usable": usable, "candidates": len(candidates) + skipped,
           "confirmed": len(candidates), "partial": skipped > 0, "hits": hits}
    if a.json:
        print(json.dumps(out, indent=2))
    else:
        print("Opening-range scan %s (%d-minute range, 5-minute bars, %s)." % (out["as_of"], a.or_minutes, C.DATA_NOTE))
        print("%d symbols, %d usable charts, %d candidates%s." % (len(syms), usable, out["candidates"],
              ", PARTIAL: only the %d most traded were confirmed (%d skipped)" % (len(candidates), skipped) if skipped else ""))
        longs = [h for h in hits if h["side"] == "long"]
        shorts = [h for h in hits if h["side"] == "short"]
        print("%d closed above their range high, %d below their range low." % (len(longs), len(shorts)))
        for h in hits[: a.show * 2]:
            print("  %s  %-12s %-5s Rs %9.2f  range %.2f to %.2f  %+.2f%%" %
                  (h["time"], h["symbol"], h["side"].upper(), h["price"], h["or_low"], h["or_high"], h["over_pct"]))
        print("A later hit is closer to the price now. A hit is a rule match, not a trade call.")
    if not a.no_write and hits:
        C.twrite("watchlist.json", out)
    return 0 if hits else 1


def cmd_market(a, cfg):
    now = C.now_ist(a.now)
    phase, text = C.market_phase(now, cfg)
    print("%s  %s" % (now.strftime("%a %d %b %Y %H:%M IST"), text))
    lines = context_lines(a.offline, now)
    for l in lines:
        print(l)
    if not lines:
        print("NO LIVE DATA: could not reach Yahoo Finance from here. Use web search for prices "
              "(the calculators still work: costs, exit plan, size, risk, slip).")
    up = [(d, n) for d, n in sorted(C.HOLIDAYS.get(now.year, {}).items()) if d >= now.date()][:3]
    if up:
        print("Next NSE holidays: " + "; ".join("%s %s" % (d.strftime("%a %d %b"), n) for d, n in up))
    print("FII/DII flows are not in a free feed this tool can read: ask Claude to look them up.")
    return 0


def main(argv):
    p = argparse.ArgumentParser(prog="idt.py scan", description="NSE chart scanner")
    p.add_argument("mode", choices=["universe", "daily", "orb", "market"])
    p.add_argument("--symbols"), p.add_argument("--watchlist")
    p.add_argument("--limit", type=int), p.add_argument("--show", type=int, default=8)
    p.add_argument("--min-price", type=float), p.add_argument("--min-turnover", type=float)
    p.add_argument("--or-minutes", type=int, default=15)
    p.add_argument("--max-confirm", type=int, default=150)
    p.add_argument("--now"), p.add_argument("--offline"), p.add_argument("--config")
    p.add_argument("--no-write", action="store_true"), p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    cfg = C.load_config(a.config)
    return {"universe": cmd_universe, "daily": cmd_daily, "orb": cmd_orb, "market": cmd_market}[a.mode](a, cfg)
