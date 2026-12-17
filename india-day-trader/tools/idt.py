#!/usr/bin/env python3
"""Day Trader Skill for India: one launcher for every tool.

    python idt.py help
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

HELP = """Day Trader Skill for India  v%s   (NSE cash market, intraday, long and short)

  python idt.py setup                          first time: your capital and rules -> trader/config.json
  python idt.py morning                        before 9:15: market, scan, news, deals in one go
  python idt.py market                         Nifty, Bank Nifty, India VIX, market open/closed

  python idt.py scan universe                  NSE stock list + price bands (once a week)
  python idt.py scan daily                     pre-market setups on daily charts
  python idt.py scan orb                       after 9:35: opening-range breakouts and breakdowns
  python idt.py news --tickers RELIANCE        headlines + NSE announcements + today's move
  python idt.py deals                          bulk/block deals and insider trades (add --read)
  python idt.py results RELIANCE               quarterly results, growth, margins, board meetings

  python idt.py entry check RELIANCE           waiting / triggered / expired (add --write)
  python idt.py entry watch RELIANCE           bar by bar until it triggers
  python idt.py exit plan --write              stop + target before you enter -> trader/plan.json
  python idt.py timemachine run                10,000 replays + the real history of the setup
  python idt.py size --write                   shares in rupees, charges included -> trader/orders.json
  python idt.py risk                           PASS / BLOCK against your rules and NSE's
  python idt.py slip show                      exactly what to tap in your broker app
  python idt.py slip took --price 1375.2       record your fill  (slip exit / flatten / log)
  python idt.py alerts add --from-plan         stop, target, flat-by alerts   (alerts check / quote / clock)
  python idt.py costs --qty 10 --buy 1370 --sell 1385    charges for one round trip

Every tool takes --help. Times are India time (IST). Data: %s.
%s
"""


def cmd_setup(argv):
    os.makedirs(C.home(), exist_ok=True)
    p = C.path("config.json")
    cur = C.read_json(p) or {}
    ex = C.read_json(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config.example.json")) or {}
    cfg = dict(ex)
    cfg.update(cur)
    print("Setting up your rules. Press Enter to keep the value in [brackets].\n")

    def ask(key, prompt, cast=float, required=False):
        d = cfg.get(key)
        while True:
            v = input("%s [%s]: " % (prompt, "" if d is None else d)).strip()
            if not v:
                if d is None and required:
                    print("  This one is needed.")
                    continue
                return d
            try:
                return cast(v.replace(",", ""))
            except ValueError:
                print("  Please type a number.")

    cfg["capital_inr"] = ask("capital_inr", "Capital for intraday trading, in rupees (only money you can afford to lose)", required=True)
    cfg["risk_per_trade_pct"] = ask("risk_per_trade_pct", "Max loss per trade, as % of capital")
    cfg["daily_loss_pct"] = ask("daily_loss_pct", "Max loss per day, as % of capital")
    cfg["max_trades_per_day"] = ask("max_trades_per_day", "Max trades per day", int)
    cfg["min_reward_risk"] = ask("min_reward_risk", "Minimum reward:risk after charges")
    cfg["leverage_x"] = ask("leverage_x", "MIS leverage to use (1 = none, brokers allow up to 5)")
    b = input("Brokerage per order: Rs 20 or 0.03%, whichever is lower (Zerodha/Groww/Upstox style). Type a flat rupee amount to change, or Enter to keep: ").strip()
    if b:
        cfg.setdefault("charges", {})
        cfg["charges"]["brokerage_max_inr"] = float(b)
        cfg["charges"]["brokerage_pct"] = 100.0  # flat fee: the cap always applies
    s = input("Allow short selling (intraday only)? [%s] y/n: " % ("y" if cfg.get("allow_short", True) else "n")).strip().lower()
    if s:
        cfg["allow_short"] = s.startswith("y")
    sq = input("Your broker's MIS auto square-off time [%s]: " % cfg.get("broker_square_off", "15:20")).strip()
    if sq:
        cfg["broker_square_off"] = sq
    import datetime as _dt
    sqt = _dt.datetime.combine(_dt.date(2000, 1, 1), C.hm(cfg.get("broker_square_off") or "15:20"))
    if C.hm(cfg.get("flat_by") or "15:10") > (sqt - _dt.timedelta(minutes=10)).time():
        cfg["flat_by"] = (sqt - _dt.timedelta(minutes=10)).strftime("%H:%M")
        print("Your flat-by time is now %s, 10 minutes before the broker's square-off." % cfg["flat_by"])
    C.write_json(p, cfg)
    full = C.load_config()
    print("\nSaved %s" % p)
    print("Capital %s, max loss per trade %s, per day %s, %s trades a day, shorts %s, leverage %sx." % (
        C.inr(full["capital_inr"], 0), C.inr(C.max_loss_per_trade(full), 0), C.inr(C.max_daily_loss(full), 0),
        full["max_trades_per_day"], "on" if full["allow_short"] else "off", full["leverage_x"]))
    return 0


def cmd_costs(argv):
    p = argparse.ArgumentParser(prog="idt.py costs")
    p.add_argument("--qty", type=int, required=True)
    p.add_argument("--buy", type=float, required=True)
    p.add_argument("--sell", type=float, required=True)
    p.add_argument("--config")
    a = p.parse_args(argv)
    cfg = C.load_config(a.config)
    c = C.costs(a.qty, a.buy, a.sell, cfg)
    gross = a.qty * (a.sell - a.buy)
    print("Intraday round trip: %d shares, buy Rs %.2f, sell Rs %.2f (turnover %s)" % (a.qty, a.buy, a.sell, C.inr(c["turnover"])))
    for k, lab in (("brokerage", "Brokerage"), ("stt", "STT (0.025% on the sell side)"), ("exchange", "NSE transaction charge"),
                   ("sebi", "SEBI fee"), ("stamp", "Stamp duty (buy side)"), ("gst", "GST 18%")):
        print("  %-34s %12s" % (lab, C.inr(c[k])))
    print("  %-34s %12s" % ("Total charges", C.inr(c["total"])))
    print("Gross %s, net %s. Break-even move: Rs %.2f a share." % (C.inr(gross, sign=True), C.inr(gross - c["total"], sign=True), c["total"] / a.qty))
    print("Rates in trader/config.json \"charges\" (estimates; your contract note is the final word).")
    return 0


def cmd_morning(argv):
    import scan, news, deals
    print("=" * 70 + "\nMARKET\n" + "=" * 70)
    scan.main(["market"] + argv)
    if not C.load_universe():
        print("\nBuilding the NSE stock list first (once)...")
        scan.main(["universe"])
    print("\n" + "=" * 70 + "\nPRE-MARKET SCAN\n" + "=" * 70)
    rc = scan.main(["daily"] + argv)
    w = C.tread("watchlist.json") or {}
    top = list(dict.fromkeys(h["symbol"] for h in w.get("hits", [])))[:8]
    if top:
        print("\n" + "=" * 70 + "\nNEWS ON THE TOP %d\n" % len(top) + "=" * 70)
        news.main(["--tickers"] + top + ["--hours", "18"])
    print("\n" + "=" * 70 + "\nBULK / BLOCK DEALS AND INSIDER TRADES\n" + "=" * 70)
    deals.main(["all", "--show", "8", "--limit", "10"])
    print("\nNext: after 9:35 run  python idt.py scan orb  then pick ONE stock for  python idt.py entry check SYMBOL")
    return 0


def main():
    C.fix_console()
    argv = sys.argv[1:]
    if not argv or argv[0] in ("help", "-h", "--help"):
        print(HELP % (C.VERSION, C.DATA_NOTE, C.SAFETY))
        return 0
    cmd, rest = argv[0], argv[1:]
    simple = {"setup": cmd_setup, "costs": cmd_costs, "morning": cmd_morning}
    if cmd in simple:
        return simple[cmd](rest)
    if cmd == "market":
        import scan
        return scan.main(["market"] + rest)
    mods = {"scan": "scan", "news": "news", "deals": "deals", "results": "results", "entry": "entry",
            "exit": "exit", "timemachine": "timemachine", "size": "size", "risk": "risk", "slip": "slip",
            "alerts": "alerts"}
    if cmd not in mods:
        print("Unknown command %r. Try:  python idt.py help" % cmd)
        return 2
    mod = __import__(mods[cmd])
    try:
        return mod.main(rest)
    except C.FetchError as e:
        print("Could not fetch data: %s\nCheck your internet connection. Yahoo/NSE sometimes block or rate-limit: wait a minute and retry." % e)
        return 1
    except BrokenPipeError:
        return 0
    except KeyboardInterrupt:
        print("\nStopped.")
        return 130


if __name__ == "__main__":
    sys.exit(main() or 0)
