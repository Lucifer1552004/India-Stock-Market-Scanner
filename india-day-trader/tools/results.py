"""india-results: quarterly results at a glance (revenue, profit, EPS, margins, growth) and
whether a results board meeting falls inside your trade."""
import argparse
import datetime as dt
import json
import os
import re
import time
import urllib.parse

import common as C
import news as N

TS = ("https://query2.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/%s"
      "?type=%s&period1=%d&period2=%d")
FIELDS = ["quarterlyTotalRevenue", "quarterlyOperatingIncome", "quarterlyNetIncome", "quarterlyDilutedEPS",
          "quarterlyGrossProfit", "quarterlyEBITDA"]


def fetch_quarters(sym, offline=None, now=None):
    now = now or C.now_ist()
    if offline:
        raw = C.read_json(os.path.join(offline, "fund.json") if os.path.isdir(offline) else offline)
    else:
        url = TS % (urllib.parse.quote(C.ysym(sym)), ",".join(FIELDS), int((now - dt.timedelta(days=800)).timestamp()),
                    int(now.timestamp()))
        raw = json.loads(C.http_get(url))
    q = {}
    for res in (raw.get("timeseries") or {}).get("result") or []:
        field = (res.get("meta") or {}).get("type", [None])[0]
        for pt in res.get(field) or []:
            if not pt:
                continue
            d = pt.get("asOfDate")
            q.setdefault(d, {})[field.replace("quarterly", "")] = (pt.get("reportedValue") or {}).get("raw")
            if pt.get("currencyCode"):
                q[d]["_cur"] = pt["currencyCode"]
    return dict(sorted(q.items()))


def fy_label(d):
    """Indian fiscal quarter: Apr-Jun = Q1. 2026-09-30 -> Q2 FY27."""
    y, m = int(d[:4]), int(d[5:7])
    qn = {6: 1, 9: 2, 12: 3, 3: 4}.get(m)
    fy = y + 1 if m >= 4 else y
    return "Q%s FY%02d" % (qn or "?", fy % 100)


def cr(x, cur="INR"):
    if x is None:
        return "-"
    return "{:,.0f}".format(x / (1e7 if cur == "INR" else 1e6))


def growth(a, b):
    if a is None or b in (None, 0):
        return None
    return (a / b - 1) * 100 * (1 if b > 0 else -1)


def upcoming_meetings(sym, uni, offline=None):
    name = N.norm((uni.get(sym) or {}).get("name", ""))
    if not name:
        return []
    out = []
    for it in N.nse_feed("Board_Meetings", offline):
        if N.norm(it.get("title", "")).startswith(name):
            out.append(re.sub(r"\s+", " ", it.get("description", "")))
    return out


def main(argv):
    p = argparse.ArgumentParser(prog="idt.py results")
    p.add_argument("symbols", nargs="+")
    p.add_argument("--now"), p.add_argument("--offline"), p.add_argument("--config")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    now = C.now_ist(a.now)
    uni = C.load_universe()
    allout = {}
    for s in [C.plain(x) for x in a.symbols]:
        try:
            q = fetch_quarters(s, a.offline, now)
        except C.FetchError as e:
            print("%s: no results data (%s)" % (s, e))
            continue
        meets = upcoming_meetings(s, uni, a.offline)
        allout[s] = {"quarters": q, "board_meetings": meets}
        if a.json:
            continue
        name = (uni.get(s) or {}).get("name") or s
        curs = {r.get("_cur") for r in q.values() if r.get("_cur")}
        cur = curs.pop() if len(curs) == 1 else ("INR" if not curs else "MIXED")
        unit = "Rs crore" if cur == "INR" else "%s millions" % cur
        print("\n%s  %s  (%s; Yahoo Finance, unofficial: check the results filed on NSE)" % (s, name, unit))
        if cur != "INR":
            print("  NOTE: Yahoo has this company's numbers in %s (it also files in the US). The rupee results are on NSE." % cur)
        print("  %-9s %-11s %12s %12s %12s %9s %8s %8s" % ("quarter", "ended", "revenue", "op. profit", "net profit", "EPS", "op.mgn", "net mgn"))
        dates = list(q.keys())
        for d in dates:
            r = q[d]
            rev, op, ni, eps = r.get("TotalRevenue"), r.get("OperatingIncome"), r.get("NetIncome"), r.get("DilutedEPS")
            om = op / rev * 100 if rev and op is not None else None
            nm = ni / rev * 100 if rev and ni is not None else None
            print("  %-9s %-11s %12s %12s %12s %9s %8s %8s" % (fy_label(d), d, cr(rev, cur), cr(op, cur), cr(ni, cur),
                  "-" if eps is None else "%.2f" % eps, "-" if om is None else "%.1f%%" % om, "-" if nm is None else "%.1f%%" % nm))
        if dates:
            last = dates[-1]
            ly = "%d%s" % (int(last[:4]) - 1, last[4:])
            prev = dates[-2] if len(dates) > 1 else None
            r, yo = q[last], q.get(ly)
            parts = []
            if yo:
                for k, lab in (("TotalRevenue", "revenue"), ("NetIncome", "net profit"), ("DilutedEPS", "EPS")):
                    g = growth(r.get(k), yo.get(k))
                    if g is not None:
                        parts.append("%s %+.1f%%" % (lab, g))
                print("  Latest %s vs %s a year earlier: %s." % (fy_label(last), fy_label(ly), ", ".join(parts) or "n/a"))
            elif prev:
                print("  (No same quarter a year earlier in the data; quarter-on-quarter only, and many businesses are seasonal.)")
            if r.get("NetIncome") and r.get("OperatingIncome") and r["NetIncome"] > r["OperatingIncome"]:
                print("  Note: net profit is above operating profit, so other income or one-offs are inside it.")
            age = (now.date() - dt.date.fromisoformat(last)).days
            if age > 120:
                print("  Note: the newest quarter here ended %d days ago. A newer result may be filed on NSE already." % age)
        if meets:
            print("  NSE board meetings just announced: " + " | ".join(meets[:3]))
            print("  If a results meeting falls inside your trade, a gap can jump past any stop. Intraday trades close before it.")
    if a.json:
        print(json.dumps(allout, indent=2))
    return 0 if allout else 1
