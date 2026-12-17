"""india-deals: who is buying and selling big. NSE bulk deals, block deals and insider-trading
(SEBI PIT) disclosures, read from NSE's own public files."""
import argparse
import csv
import io
import json
import os
import re
import time
import xml.etree.ElementTree as ET

import common as C
import news as N

BULK = "https://nsearchives.nseindia.com/content/equities/bulk.csv"
BLOCK = "https://nsearchives.nseindia.com/content/equities/block.csv"

PROMOTER_HINT = re.compile(r"promoter", re.I)
FUND_HINT = re.compile(r"mutual fund|\bmf\b|asset management|amc|insurance|pension|fund\b|capital|investments?|"
                       r"securities|odi|fpi|trust|bank|life", re.I)


def read_csv(url, offline_file=None):
    if offline_file:
        if not os.path.exists(offline_file):
            return []
        text = C.read_text(offline_file)
    else:
        text = C.http_get(url).decode("utf-8", "replace")
    rows = []
    for r in csv.DictReader(io.StringIO(text)):
        r = {(k or "").strip(): (v or "").strip() for k, v in r.items()}
        if not r.get("Symbol"):
            continue
        try:
            qty = int(float(r.get("Quantity Traded", "0").replace(",", "")))
            price = float(r.get("Trade Price / Wght. Avg. Price", "0").replace(",", ""))
        except ValueError:
            continue
        rows.append({"date": r.get("Date"), "symbol": r["Symbol"], "name": r.get("Security Name"),
                     "client": r.get("Client Name"), "side": r.get("Buy/Sell", "").upper(), "qty": qty,
                     "price": price, "value_cr": qty * price / 1e7, "remarks": r.get("Remarks", "")})
    return rows


def insider_xml(data):
    root = ET.fromstring(data)
    out = {}
    for e in root.iter():
        tag = e.tag.split("}")[-1]
        if e.text and e.text.strip() and tag not in out:
            out[tag] = e.text.strip()
    num = lambda k: float(out[k]) if out.get(k) not in (None, "", "NA") and re.match(r"^-?[\d.]+$", out[k]) else None
    return {"symbol": out.get("NSESymbol"), "company": out.get("NameOfTheCompany"),
            "person": out.get("NameOfThePerson"), "category": out.get("CategoryOfPerson"),
            "type": out.get("SecuritiesAcquiredOrDisposedTransactionType"),
            "qty": num("SecuritiesAcquiredOrDisposedNumberOfSecurity"),
            "value_inr": num("SecuritiesAcquiredOrDisposedValueOfSecurity"),
            "pct_before": num("SecuritiesHeldPriorToAcquisitionOrDisposalPercentageOfShareholding"),
            "pct_after": num("SecuritiesHeldPostAcquistionOrDisposalPercentageOfShareholding"),
            "mode": out.get("ModeOfAcquisitionOrDisposal"),
            "from": out.get("DateOfAllotmentAdviceOrAcquisitionOfSharesOrSaleOfSharesSpecifyFromDate"),
            "to": out.get("DateOfAllotmentAdviceOrAcquisitionOfSharesOrSaleOfSharesSpecifyToDate"),
            "intimated": out.get("DateOfIntimationToCompany"), "instrument": out.get("TypeOfInstrument")}


def who(client):
    if PROMOTER_HINT.search(client or ""):
        return "promoter"
    if FUND_HINT.search(client or ""):
        return "institution"
    return "other"


def cmd_bulk(a, now, watch):
    out = {}
    for kind, url in (("bulk", BULK), ("block", BLOCK)):
        f = os.path.join(a.offline, "%s.csv" % kind) if a.offline else None
        try:
            out[kind] = read_csv(url, f)
        except C.FetchError as e:
            print("%s deals: could not read NSE (%s)" % (kind, e))
            out[kind] = []
    if a.json:
        print(json.dumps(out, indent=2))
        return 0
    for kind in ("block", "bulk"):
        rows = out[kind]
        if a.symbols:
            rows = [r for r in rows if r["symbol"] in a.symbols]
        dates = sorted({r["date"] for r in rows})
        print("\n%s DEALS%s: %d trade(s)%s" % (kind.upper(), " (%s)" % ", ".join(dates) if dates else "", len(rows),
              "" if a.symbols else ", biggest first"))
        if kind == "bulk":
            print("  (a bulk deal is one client trading over 0.5% of a company's shares in a day)")
        else:
            print("  (a block deal is a big negotiated trade in NSE's separate block-deal window)")
        rows.sort(key=lambda r: -r["value_cr"])
        for r in rows[: a.show]:
            print("  %-11s %-4s %12s sh @ %9.2f = Rs %7.2f cr  %s%s%s" % (
                r["symbol"], r["side"], "{:,}".format(r["qty"]), r["price"], r["value_cr"], r["client"][:46],
                "  [%s]" % who(r["client"]) if who(r["client"]) != "other" else "",
                "  <- on your list" if r["symbol"] in watch else ""))
    # net by symbol for the watchlist
    mine = {}
    for kind in ("block", "bulk"):
        for r in out[kind]:
            if r["symbol"] in watch:
                m = mine.setdefault(r["symbol"], 0.0)
                mine[r["symbol"]] = m + (r["value_cr"] if r["side"] == "BUY" else -r["value_cr"])
    if mine:
        print("\nYour stocks, net bought (+) or sold (-) in these deals: " +
              ", ".join("%s %+.2f cr" % kv for kv in sorted(mine.items())))
    print("\nThese are yesterday's/today's disclosed trades: public facts, not tips. One side's buy is someone else's sell.")
    return 0


def cmd_insider(a, now, watch):
    f = a.offline and os.path.join(a.offline, "rss_Insider_Trading.xml")
    try:
        items = N.rss_items(N.fetch(N.NSE_RSS % "Insider_Trading", f))
    except C.FetchError as e:
        print("Insider trades: could not read NSE (%s)" % e)
        return 1
    if not items:
        print("No insider-trading items in NSE's feed right now.")
        return 1
    newest = items[0].get("pubDate")
    print("NSE insider-trading feed (SEBI PIT disclosures): %d latest filings, newest %s IST." % (len(items), newest))
    nt = N.parse_time(newest)
    if nt and (now - nt).days > 7:
        print("NOTE: NSE's feed looks stale (newest item is %d days old). For current filings open "
              "https://www.nseindia.com/companies-listing/corporate-filings-insider-trading in a browser, "
              "or ask Claude to search for them." % (now - nt).days)
    rows = []
    for it in items[: a.limit]:
        link = it.get("link", "")
        rec = {"company": it.get("title"), "filed": it.get("pubDate"), "link": link}
        if a.read and link.endswith(".xml"):
            try:
                data = C.read_text(os.path.join(a.offline, "it.xml"), True) if a.offline else C.http_get(link, tries=2)
                rec.update(insider_xml(data))
            except Exception as e:
                rec["error"] = str(e)
            if not a.offline:
                time.sleep(0.4)
        rows.append(rec)
    if a.symbols:
        rows = [r for r in rows if r.get("symbol") in a.symbols or any(N.norm(r["company"] or "").startswith(N.norm(s)) for s in a.symbols)]
    if a.json:
        print(json.dumps(rows, indent=2))
        return 0
    for r in rows:
        if r.get("person"):
            val = " = %s" % C.inr(r["value_inr"], 0) if r.get("value_inr") else ""
            pct = " (holding %.2f%% -> %.2f%%)" % (r["pct_before"], r["pct_after"]) if r.get("pct_before") is not None and r.get("pct_after") is not None else ""
            print("  %-12s %s: %s (%s) %s %s %s%s, %s, traded %s, told company %s%s" % (
                r.get("symbol") or "?", r["company"], r["person"], r.get("category"), (r.get("type") or "").upper(),
                "{:,.0f}".format(r["qty"]) if r.get("qty") else "?", r.get("instrument") or "", val, r.get("mode"),
                r.get("from"), r.get("intimated"), pct + ("  <- on your list" if r.get("symbol") in watch else "")))
        else:
            print("  %s  filed %s  %s" % (r["company"], r["filed"], r["link"]))
    if not a.read:
        print("Add --read to open each filing and show who, buy or sell, how many and the value.")
    print("Insiders must report within 2 trading days (SEBI PIT rules), so these trades are already days old. "
          "Many are ESOPs, gifts or pledges, not market buys: check the mode.")
    return 0


def main(argv):
    p = argparse.ArgumentParser(prog="idt.py deals")
    p.add_argument("mode", choices=["bulk", "insider", "all"], nargs="?", default="all")
    p.add_argument("--symbols", nargs="+"), p.add_argument("--show", type=int, default=15)
    p.add_argument("--read", action="store_true"), p.add_argument("--limit", type=int, default=20)
    p.add_argument("--now"), p.add_argument("--offline"), p.add_argument("--config")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    now = C.now_ist(a.now)
    if a.symbols:
        a.symbols = [C.plain(s) for s in a.symbols]
    watch = set(a.symbols or [])
    w = C.tread("watchlist.json") or {}
    watch |= {h["symbol"] for h in w.get("hits", [])}
    plan = C.tread("plan.json")
    if plan:
        watch.add(plan["symbol"])
    rc = 0
    if a.mode in ("bulk", "all"):
        rc |= cmd_bulk(a, now, watch)
    if a.mode in ("insider", "all"):
        print()
        rc |= cmd_insider(a, now, watch)
    return rc
