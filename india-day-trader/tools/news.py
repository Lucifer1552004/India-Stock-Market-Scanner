"""india-news: what is new on your stocks: Indian headlines, NSE announcements, board meetings, today's move."""
import argparse
import datetime as dt
import email.utils
import hashlib
import json
import os
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET

import common as C

NSE_RSS = "https://nsearchives.nseindia.com/content/RSS/%s.xml"
GNEWS = "https://news.google.com/rss/search?q=%s&hl=en-IN&gl=IN&ceid=IN:en"

TAGS = [
    ("results", r"\bresults?\b|\bq[1-4]\b|quarter|\bprofit\b|\bpat\b|ebitda|revenue|earnings|net loss|financial results"),
    ("order", r"order win|bags? (an )?order|\border\b.*\b(worth|valued)|contract|\bloa\b|letter of award"),
    ("deal", r"acqui|merger|amalgamat|demerger|stake|block deal|bulk deal|joint venture|\bjv\b|takeover|open offer"),
    ("rating", r"upgrade|downgrade|target price|\bbuy\b rating|\bsell\b rating|overweight|underweight|initiates? coverage|brokerage"),
    ("regulatory", r"\bsebi\b|\brbi\b|\bcci\b|nclt|penalty|show cause|probe|\bed\b raid|income tax|gst notice|ban\b|licen[cs]e"),
    ("capital", r"\bqip\b|rights issue|\bofs\b|offer for sale|\bipo\b|fund ?rais|preferential|ncd|warrants"),
    ("people", r"\bceo\b|\bmd\b|managing director|chairman|resign|appoint|cfo|board meeting"),
    ("corporate", r"dividend|split|bonus|buyback|record date|ex-date"),
    ("risk", r"fraud|default|insolven|auditor|pledge|downgrade|fire\b|strike|recall|lawsuit|litigation|plunge|crash"),
    ("macro", r"\bnifty\b|sensex|\bfii\b|\bdii\b|\bfpi\b|repo rate|inflation|crude|rupee|budget|monsoon|tariff"),
]


def tags_for(text):
    t = text.lower()
    return [name for name, rx in TAGS if re.search(rx, t)]


def parse_time(s):
    s = (s or "").strip()
    if not s:
        return None
    try:
        d = email.utils.parsedate_to_datetime(s)
        return d.astimezone(C.IST)
    except Exception:
        pass
    for fmt in ("%d-%b-%Y %H:%M:%S", "%d-%b-%Y %H:%M"):
        try:
            return dt.datetime.strptime(s, fmt).replace(tzinfo=C.IST)
        except ValueError:
            pass
    return None


def rss_items(xml_bytes):
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return []
    out = []
    for it in root.iter("item"):
        d = {c.tag: (c.text or "").strip() for c in it}
        out.append(d)
    return out


def fetch(url, offline_file=None):
    if offline_file:
        if not os.path.exists(offline_file):
            return b""
        return C.read_text(offline_file, True)
    return C.http_get(url, tries=2)


def nse_feed(name, offline=None):
    f = os.path.join(offline, "rss_%s.xml" % name) if offline else None
    try:
        return rss_items(fetch(NSE_RSS % name, f))
    except C.FetchError:
        return []


def norm(s):
    s = s.lower().replace("&", " and ")
    s = re.sub(r"\b(limited|ltd|the)\b", " ", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def match_company(title, names):
    t = norm(title)
    return [sym for sym, n in names.items() if n and t.startswith(n)]


def tickers_from(a):
    if a.tickers:
        return [C.plain(x) for x in a.tickers]
    out = []
    w = C.tread("watchlist.json") or {}
    out += [h["symbol"] for h in w.get("hits", [])][:15]
    p = C.tread("plan.json")
    if p:
        out.append(p["symbol"])
    j = C.tread("state/journal.json") or {}
    out += [t["symbol"] for t in j.get("trades", []) if t.get("status") == "open"]
    return list(dict.fromkeys(out))


def main(argv):
    p = argparse.ArgumentParser(prog="idt.py news")
    p.add_argument("--tickers", nargs="+")
    p.add_argument("--hours", type=float, default=24)
    p.add_argument("--move-pct", type=float, default=3.0)
    p.add_argument("--all", action="store_true", help="show items already seen")
    p.add_argument("--no-headlines", action="store_true"), p.add_argument("--no-nse", action="store_true")
    p.add_argument("--now"), p.add_argument("--offline"), p.add_argument("--config")
    p.add_argument("--dry-run", action="store_true"), p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    cfg = C.load_config(a.config)
    now = C.now_ist(a.now)
    syms = tickers_from(a)
    if not syms:
        C.die("Which stocks? python idt.py news --tickers RELIANCE TCS   (or run the scanner first)", 1)
    uni = C.load_universe()
    names = {s: norm((uni.get(s) or {}).get("name", "")) for s in syms}
    since = now - dt.timedelta(hours=a.hours)
    state = C.tread("state/news.json") or {"seen": {}}
    seen = state["seen"]
    items = []
    # 1. NSE announcements and board meetings (one request each, all companies)
    if not a.no_nse:
        for feed, kind in (("Online_announcements", "NSE announcement"), ("Board_Meetings", "NSE board meeting"),
                           ("Corporate_action", "NSE corporate action")):
            for it in nse_feed(feed, a.offline):
                title = it.get("title", "")
                hits = match_company(title, names)
                if not hits:
                    continue
                t = parse_time(it.get("pubDate"))
                desc = re.sub(r"\s+", " ", it.get("description", ""))
                items.append({"symbols": hits, "time": t, "source": kind, "title": "%s: %s" % (title.strip(), desc),
                              "link": it.get("link"), "tags": tags_for(desc) + (["corporate"] if feed != "Online_announcements" else [])})
    # 2. Headlines, one Google News query per stock
    if not a.no_headlines:
        for s in syms:
            nm = (uni.get(s) or {}).get("name") or s
            days = max(1, int((a.hours + 23) // 24))
            q = '"%s" share OR stock when:%dd' % (re.sub(r"\s+(Limited|Ltd\.?)$", "", nm), days)
            f = os.path.join(a.offline, "gnews-%s.xml" % s) if a.offline else None
            try:
                core = norm(re.sub(r"\s+(Limited|Ltd\.?)$", "", nm))
                for it in rss_items(fetch(GNEWS % urllib.parse.quote(q), f)):
                    tt = norm(it.get("title", ""))
                    if core not in tt and not re.search(r"\b%s\b" % re.escape(s.lower()), tt):
                        continue  # search noise: the headline does not name the company
                    t = parse_time(it.get("pubDate"))
                    items.append({"symbols": [s], "time": t, "source": it.get("source") or "news",
                                  "title": it.get("title", ""), "link": it.get("link"), "tags": tags_for(it.get("title", ""))})
            except C.FetchError as e:
                print("Headlines for %s: %s" % (s, e))
            if not a.offline:
                time.sleep(0.6)
    # filter: window, unseen, newest first
    fresh = []
    for it in items:
        if it["time"] and it["time"] < since:
            continue
        key = hashlib.sha1((it["title"] + (it.get("link") or "")).encode()).hexdigest()[:16]
        it["id"] = key
        if key in seen and not a.all:
            continue
        fresh.append(it)
    fresh.sort(key=lambda x: x["time"] or now, reverse=True)
    # 3. Today's move
    moves = {}
    if not a.offline:
        try:
            data, _ = C.spark(syms, "5d", "1d")
            for s, d in data.items():
                cl = d["closes"]
                if len(cl) >= 2:
                    pr = d["meta"].get("regularMarketPrice") or cl[-1]
                    prev = cl[-2] if d["ts"][-1].date() == now.date() else cl[-1]
                    moves[s] = (pr, prev, (pr / prev - 1) * 100)
        except Exception:
            pass
    if a.json:
        print(json.dumps({"as_of": now.isoformat(), "items": fresh, "moves": moves}, indent=2, default=str))
    else:
        print("News check %s IST, last %g hours, %d stocks: %d new item(s)." % (now.strftime("%Y-%m-%d %H:%M"), a.hours, len(syms), len(fresh)))
        for s in syms:
            mine = [it for it in fresh if s in it["symbols"]]
            mv = moves.get(s)
            line = "\n%s" % s
            if mv:
                line += "  Rs %.2f  %+.2f%% vs previous close %.2f%s" % (mv[0], mv[2], mv[1], "  MOVING" if abs(mv[2]) >= a.move_pct else "")
            print(line)
            if not mine:
                print("  nothing new" + ("  (a big move with no news is worth noticing)" if mv and abs(mv[2]) >= a.move_pct else ""))
            for it in mine[:8]:
                ts = it["time"].strftime("%d %b %H:%M") if it["time"] else "?"
                print("  %s  [%s] %s%s" % (ts, it["source"], it["title"][:150], "  {" + ", ".join(it["tags"]) + "}" if it["tags"] else ""))
                if it.get("link") and it["source"].startswith("NSE"):
                    print("          %s" % it["link"])
        print("\nHeadlines are leads, not facts: open the NSE filing before acting on a story.")
    if not a.dry_run:
        for it in fresh:
            seen[it["id"]] = now.date().isoformat()
        cutoff = (now - dt.timedelta(days=30)).date().isoformat()
        state["seen"] = {k: v for k, v in seen.items() if v >= cutoff}
        C.twrite("state/news.json", state)
    return 0 if fresh else 1
