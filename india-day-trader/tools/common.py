"""Shared helpers for the Day Trader Skill for India.

Standard library only (Python 3.8+). Everything here is about the NSE cash
market: Indian Standard Time, the NSE session and holidays, free Yahoo
Finance charts for NSE symbols (RELIANCE -> RELIANCE.NS), NSE tick sizes,
Indian intraday charges, and rupee formatting.
"""
import datetime as dt
import gzip
import hashlib
import json
import math
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

VERSION = "1.0.0"
UA = "india-day-trader/1.0 (personal use)"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))

# --------------------------------------------------------------------------
# NSE calendar
# --------------------------------------------------------------------------
# Capital Market segment trading holidays, NSE circular NSE/CMTR/71775
# (December 12, 2025). Checked against Nifty 50 daily bars: every weekday
# missing from Jan 1 to Nov 25 2026 is on this list, and nothing else is.
HOLIDAYS = {
    2026: {
        dt.date(2026, 1, 26): "Republic Day",
        dt.date(2026, 3, 3): "Holi",
        dt.date(2026, 3, 26): "Shri Ram Navami",
        dt.date(2026, 3, 31): "Shri Mahavir Jayanti",
        dt.date(2026, 4, 3): "Good Friday",
        dt.date(2026, 4, 14): "Dr. Baba Saheb Ambedkar Jayanti",
        dt.date(2026, 5, 1): "Maharashtra Day",
        dt.date(2026, 5, 28): "Bakri Id",
        dt.date(2026, 6, 26): "Muharram",
        dt.date(2026, 9, 14): "Ganesh Chaturthi",
        dt.date(2026, 10, 2): "Mahatma Gandhi Jayanti",
        dt.date(2026, 10, 20): "Dussehra",
        dt.date(2026, 11, 10): "Diwali-Balipratipada",
        dt.date(2026, 11, 24): "Prakash Gurpurb Sri Guru Nanak Dev",
        dt.date(2026, 12, 25): "Christmas",
    },
}
# Muhurat trading: a short special evening session on Diwali. NSE announces
# the exact timing a few weeks before; put it in config "muhurat".
MUHURAT_DATES = {2026: dt.date(2026, 11, 8)}

PRE_OPEN_START = dt.time(9, 0)     # order entry 9:00-9:08, matching 9:08-9:15
OPEN = dt.time(9, 15)
CLOSE = dt.time(15, 30)
POST_CLOSE_END = dt.time(16, 0)    # closing-price session 15:40-16:00
SESSION_MINUTES = 375              # 9:15 to 15:30
BARS_5M = 75                       # 5-minute bars in a full session

DATA_NOTE = "Yahoo Finance, free and unofficial: delayed, can lag or have gaps"

# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------
DEFAULTS = {
    "capital_inr": None,
    "cash_buffer_pct": 10,
    "risk_per_trade_pct": 1.0,
    "max_loss_per_trade_inr": None,
    "daily_loss_pct": 3.0,
    "max_daily_loss_inr": None,
    "max_trades_per_day": 3,
    "min_reward_risk": 1.5,
    "require_stop": True,
    "allow_short": True,
    "leverage_x": 1,
    "max_position_pct": 100,
    "max_order_inr": None,
    "min_order_inr": 500,
    "no_entries_before": "09:30",
    "no_entries_after": "14:45",
    "flat_by": "15:10",
    "broker_square_off": "15:20",
    "blocked": [],
    "min_price": 50,
    "min_turnover_cr": 10,
    "avoid_bands": [2, 5],
    "extra_holidays": [],
    "muhurat": None,
    "charges": {
        "brokerage_pct": 0.03,
        "brokerage_max_inr": 20,
        "stt_sell_pct": 0.025,
        "exchange_pct": 0.00297,
        "sebi_per_crore": 10,
        "stamp_buy_pct": 0.003,
        "gst_pct": 18,
    },
    # NSE price-based tick sizes: [upper price bound, tick]
    "tick_table": [[250, 0.01], [1000, 0.05], [5000, 0.10], [10000, 0.50],
                   [20000, 1.00], [None, 5.00]],
}


def home():
    """The trader/ folder: $IDT_HOME, else ./trader in the current folder."""
    return os.environ.get("IDT_HOME") or os.path.join(os.getcwd(), "trader")


def path(*parts):
    return os.path.join(home(), *parts)


def read_json(p, default=None):
    """Read a JSON (or .json.gz) file by its real path."""
    if not p or not os.path.exists(p):
        return default
    opener = gzip.open if p.endswith(".gz") else open
    with opener(p, "rt", encoding="utf-8") as f:
        return json.load(f)


def read_text(p, binary=False):
    with open(p, "rb" if binary else "r", **({} if binary else {"encoding": "utf-8", "errors": "replace"})) as f:
        return f.read()


def write_json(p, obj):
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False, default=str)
    os.replace(tmp, p)
    return p


def tread(name, default=None):
    """Read a file inside the trader/ folder, e.g. tread("state/risk.json")."""
    return read_json(path(*name.split("/")), default)


def twrite(name, obj):
    return write_json(path(*name.split("/")), obj)


def load_config(file=None):
    cfg = json.loads(json.dumps(DEFAULTS))
    user = read_json(file) if file else tread("config.json")
    if user:
        for k, v in user.items():
            if k.startswith("_"):
                continue
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
        cfg["_loaded"] = True
    else:
        cfg["_loaded"] = False
    return cfg


def max_loss_per_trade(cfg):
    if cfg.get("max_loss_per_trade_inr"):
        return float(cfg["max_loss_per_trade_inr"])
    if cfg.get("capital_inr"):
        return round(float(cfg["capital_inr"]) * float(cfg["risk_per_trade_pct"]) / 100, 2)
    return None


def max_daily_loss(cfg):
    if cfg.get("max_daily_loss_inr"):
        return float(cfg["max_daily_loss_inr"])
    if cfg.get("capital_inr"):
        return round(float(cfg["capital_inr"]) * float(cfg["daily_loss_pct"]) / 100, 2)
    return None


def need_capital(cfg):
    if not cfg.get("capital_inr"):
        die("Your capital is not set. Run:  python idt.py setup   "
            "(or put \"capital_inr\" in trader/config.json).")
    return float(cfg["capital_inr"])


# --------------------------------------------------------------------------
# Clock
# --------------------------------------------------------------------------
def now_ist(override=None):
    if override:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M"):
            try:
                return dt.datetime.strptime(override, fmt).replace(tzinfo=IST)
            except ValueError:
                pass
        die("Could not read --now %r. Use \"YYYY-MM-DD HH:MM\" (India time)." % override)
    return dt.datetime.now(IST)


def hm(s):
    if s is None:
        return None
    if isinstance(s, dt.time):
        return s
    h, m = str(s).strip().split(":")[:2]
    return dt.time(int(h), int(m))


def fmt_hm(t):
    return "%02d:%02d" % (t.hour, t.minute)


def from_ts(ts):
    return dt.datetime.fromtimestamp(int(ts), IST)


def holiday_name(d, cfg=None):
    name = HOLIDAYS.get(d.year, {}).get(d)
    if name:
        return name
    for x in (cfg or {}).get("extra_holidays") or []:
        if str(x).startswith(d.isoformat()):
            return str(x)[11:] or "holiday (from your config)"
    return None


def year_known(y):
    return y in HOLIDAYS


def is_trading_day(d, cfg=None):
    return d.weekday() < 5 and not holiday_name(d, cfg)


def next_trading_day(d, cfg=None):
    x = d + dt.timedelta(days=1)
    while not is_trading_day(x, cfg):
        x += dt.timedelta(days=1)
    return x


def market_phase(now, cfg=None):
    """(phase, text). phase: holiday, weekend, before, pre-open, open, post-close, closed."""
    d, t = now.date(), now.time()
    note = ""
    if not year_known(d.year):
        note = " (NSE's %d holiday list is not built in yet: add holidays to config \"extra_holidays\")" % d.year
    if MUHURAT_DATES.get(d.year) == d:
        m = (cfg or {}).get("muhurat") or {}
        return "muhurat", ("Muhurat trading day (special Diwali session%s). Normal setups do not apply." %
                           (", %s-%s" % (m.get("start"), m.get("end")) if m.get("start") else ": check NSE for the timing"))
    if d.weekday() >= 5:
        return "weekend", "NSE closed: weekend. Next session %s 09:15 IST.%s" % (next_trading_day(d, cfg).strftime("%a %d %b"), note)
    h = holiday_name(d, cfg)
    if h:
        return "holiday", "NSE closed: %s. Next session %s 09:15 IST." % (h, next_trading_day(d, cfg).strftime("%a %d %b"))
    if t < PRE_OPEN_START:
        return "before", "NSE not open yet: pre-open 09:00, market 09:15 IST.%s" % note
    if t < OPEN:
        return "pre-open", "NSE pre-open session (orders 09:00-09:08, matching till 09:15). Market opens 09:15 IST."
    if t < CLOSE:
        return "open", "NSE OPEN, regular session 09:15-15:30 IST.%s" % note
    if t < POST_CLOSE_END:
        return "post-close", "NSE regular session closed at 15:30 (closing-price session till 16:00)."
    return "closed", "NSE closed for the day. Next session %s 09:15 IST." % next_trading_day(d, cfg).strftime("%a %d %b")


# --------------------------------------------------------------------------
# Prices, ticks, money
# --------------------------------------------------------------------------
def tick_for(price, cfg=None):
    table = (cfg or DEFAULTS).get("tick_table") or DEFAULTS["tick_table"]
    for upper, tick in table:
        if upper is None or price < upper:
            return float(tick)
    return 0.05


def round_tick(price, tick, how="nearest"):
    n = price / tick
    eps = 1e-9
    if how == "down":
        n = math.floor(n + eps)
    elif how == "up":
        n = math.ceil(n - eps)
    else:
        n = math.floor(n + 0.5 + eps)
    return round(n * tick, 2)


def inr(x, dec=2, sign=False):
    """Indian digit grouping: 1,23,45,678.90"""
    if x is None:
        return "-"
    neg = x < 0
    s = ("%." + str(dec) + "f") % abs(x)
    whole, _, frac = s.partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts + [tail])
    out = "Rs " + whole + ("." + frac if frac else "")
    if neg:
        return "-" + out
    return ("+" + out) if sign and x > 0 else out


def px(x):
    return "-" if x is None else "%.2f" % x


def costs(qty, buy_price, sell_price, cfg=None):
    """Estimated intraday (MIS) equity charges for one round trip on NSE."""
    c = dict(DEFAULTS["charges"])
    c.update((cfg or {}).get("charges") or {})
    buy_v, sell_v = qty * buy_price, qty * sell_price
    def brok(v):
        return min(v * c["brokerage_pct"] / 100, c["brokerage_max_inr"])
    brokerage = brok(buy_v) + brok(sell_v)
    stt = round(sell_v * c["stt_sell_pct"] / 100)  # STT is rounded to the rupee
    exch = (buy_v + sell_v) * c["exchange_pct"] / 100
    sebi = (buy_v + sell_v) * c["sebi_per_crore"] / 1e7
    stamp = round(buy_v * c["stamp_buy_pct"] / 100)
    gst = (brokerage + exch + sebi) * c["gst_pct"] / 100
    total = brokerage + stt + exch + sebi + stamp + gst
    r = lambda v: round(v, 2)
    return {"brokerage": r(brokerage), "stt": r(stt), "exchange": r(exch), "sebi": r(sebi),
            "stamp": r(stamp), "gst": r(gst), "total": r(total),
            "turnover": r(buy_v + sell_v)}


def fingerprint(order):
    keep = {k: order.get(k) for k in ("symbol", "side", "qty", "product", "order_type",
                                      "limit_price", "stop_loss", "target", "date")}
    return hashlib.sha256(json.dumps(keep, sort_keys=True).encode()).hexdigest()[:16]


# --------------------------------------------------------------------------
# Network
# --------------------------------------------------------------------------
class FetchError(Exception):
    pass


def http_get(url, timeout=25, tries=3, pause=5.0):
    last = None
    for i in range(tries):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    data = gzip.decompress(data)
                return data
        except urllib.error.HTTPError as e:
            last = "HTTP %s" % e.code
            if e.code in (429, 500, 502, 503, 504) and i + 1 < tries:
                time.sleep(pause * (i + 1))
                continue
            if e.code == 404:
                break
        except Exception as e:  # network down, DNS, timeout, blocked
            last = str(e)
            if i + 1 < tries:
                time.sleep(1.5)
                continue
    raise FetchError("%s: %s" % (url.split("?")[0], last))


def ysym(sym):
    s = sym.strip().upper()
    if s.startswith("^") or "." in s:
        return s
    return s + ".NS"


def plain(sym):
    s = sym.strip().upper()
    return s[:-3] if s.endswith(".NS") else s


def _load_offline(offline, symbol):
    if os.path.isdir(offline):
        for name in (plain(symbol), ysym(symbol)):
            for ext in (".json", ".json.gz"):
                p = os.path.join(offline, name + ext)
                if os.path.exists(p):
                    return read_json(p)
        raise FetchError("no saved chart for %s in %s" % (symbol, offline))
    return read_json(offline)


def chart(symbol, range_="1d", interval="5m", offline=None):
    """{symbol, meta, bars}. Each bar: t (IST datetime, bar start), o h l c v."""
    if offline:
        raw = _load_offline(offline, symbol)
    else:
        url = ("https://query2.finance.yahoo.com/v8/finance/chart/%s?range=%s&interval=%s"
               % (urllib.parse.quote(ysym(symbol)), range_, interval))
        try:
            raw = json.loads(http_get(url))
        except FetchError:
            raw = json.loads(http_get(url.replace("query2", "query1"), tries=2))
    res = (raw.get("chart") or {}).get("result")
    if not res:
        err = (raw.get("chart") or {}).get("error") or {}
        raise FetchError("%s: %s" % (symbol, err.get("description") or "no data"))
    r = res[0]
    q = (r.get("indicators") or {}).get("quote") or [{}]
    q = q[0]
    bars = []
    for i, ts in enumerate(r.get("timestamp") or []):
        c = (q.get("close") or [None])[i] if i < len(q.get("close") or []) else None
        if c is None:
            continue
        o, h, l = q["open"][i], q["high"][i], q["low"][i]
        v = (q.get("volume") or [0])[i] or 0
        bars.append({"t": from_ts(ts), "o": o if o is not None else c,
                     "h": h if h is not None else c, "l": l if l is not None else c,
                     "c": c, "v": v})
    return {"symbol": plain(symbol), "meta": r.get("meta") or {}, "bars": bars}


def spark(symbols, range_="3mo", interval="1d", offline=None, pause=0.3, progress=None):
    """{SYMBOL: {meta, ts, closes}} for many symbols, 20 per request."""
    out, failed = {}, []
    if offline:
        files = offline if isinstance(offline, list) else [offline]
        for f in files:
            raw = read_json(f)
            for item in raw["spark"]["result"]:
                _spark_item(item, out)
        return out, [s for s in symbols if plain(s) not in out]
    syms = [ysym(s) for s in symbols]
    for i in range(0, len(syms), 20):
        chunk = syms[i:i + 20]
        url = ("https://query2.finance.yahoo.com/v7/finance/spark?symbols=%s&range=%s&interval=%s"
               % (",".join(urllib.parse.quote(s) for s in chunk), range_, interval))
        try:
            raw = json.loads(http_get(url))
            for item in raw["spark"]["result"]:
                _spark_item(item, out)
        except Exception:
            failed.extend(plain(s) for s in chunk)
        if progress:
            progress(min(i + 20, len(syms)), len(syms))
        time.sleep(pause)
    failed += [plain(s) for s in syms if plain(s) not in out and plain(s) not in failed]
    return out, failed


def _spark_item(item, out):
    resp = item.get("response") or []
    if not resp:
        return
    r = resp[0]
    q = ((r.get("indicators") or {}).get("quote") or [{}])[0]
    ts = r.get("timestamp") or []
    closes = q.get("close") or []
    pairs = [(from_ts(t), c) for t, c in zip(ts, closes) if c is not None]
    out[plain(item.get("symbol", ""))] = {"meta": r.get("meta") or {},
                                         "ts": [p[0] for p in pairs], "closes": [p[1] for p in pairs]}


# --------------------------------------------------------------------------
# Bars
# --------------------------------------------------------------------------
def interval_min(interval):
    return int(str(interval).rstrip("m"))


def on_grid(t, minutes):
    base = dt.datetime.combine(t.date(), OPEN, IST)
    secs = (t - base).total_seconds()
    return secs >= 0 and t.second == 0 and int(secs) % (minutes * 60) == 0


def day_bars(bars, day, minutes, now=None):
    """Closed, on-grid regular-session bars of one day."""
    out = []
    for b in bars:
        t = b["t"]
        if t.date() != day or t.time() < OPEN or t.time() >= CLOSE:
            continue
        if not on_grid(t, minutes):
            continue
        if now is not None and t + dt.timedelta(minutes=minutes) > now:
            continue
        out.append(b)
    return out


def sessions(bars, minutes=5):
    by = {}
    for b in bars:
        if b["t"].time() < OPEN or b["t"].time() >= CLOSE or not on_grid(b["t"], minutes):
            continue
        by.setdefault(b["t"].date(), []).append(b)
    return dict(sorted(by.items()))


def bar_close_time(b, minutes):
    return b["t"] + dt.timedelta(minutes=minutes)


def opening_range(bars, or_minutes, minutes):
    n = max(1, or_minutes // minutes)
    rng = [b for b in bars if b["t"].time() < (dt.datetime.combine(dt.date(2000, 1, 1), OPEN)
                                              + dt.timedelta(minutes=or_minutes)).time()]
    if not rng:
        return None
    return {"high": max(b["h"] for b in rng), "low": min(b["l"] for b in rng),
            "bars": len(rng), "expected": n,
            "end": (dt.datetime.combine(dt.date(2000, 1, 1), OPEN) + dt.timedelta(minutes=or_minutes)).time(),
            "volume_avg": sum(b["v"] for b in rng) / len(rng)}


def atr(bars, n=14):
    if len(bars) < 2:
        return None, 0
    trs = []
    for i in range(1, len(bars)):
        h, l, pc = bars[i]["h"], bars[i]["l"], bars[i - 1]["c"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    use = trs[-n:]
    return sum(use) / len(use), len(use)


def rsi(closes, n=14):
    if len(closes) < n + 1:
        return None
    gains = losses = 0.0
    for i in range(1, n + 1):
        d = closes[i] - closes[i - 1]
        gains += max(d, 0)
        losses += max(-d, 0)
    ag, al = gains / n, losses / n
    for i in range(n + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        ag = (ag * (n - 1) + max(d, 0)) / n
        al = (al * (n - 1) + max(-d, 0)) / n
    if al == 0:
        return 100.0
    return 100 - 100 / (1 + ag / al)


# --------------------------------------------------------------------------
# Universe (NSE equity list + price bands)
# --------------------------------------------------------------------------
def load_universe():
    p = path("universe.txt")
    out = {}
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            for line in f:
                parts = line.rstrip("\n").split("|")
                if len(parts) >= 4 and not line.startswith("#"):
                    out[parts[0]] = {"name": parts[1], "series": parts[2], "band": parts[3]}
    return out


def band_pct(band):
    try:
        return float(band)
    except (TypeError, ValueError):
        return None


def company_words(name):
    n = name.lower().replace("&", " and ")
    for w in (" limited", " ltd.", " ltd", " (india)", " india"):
        if n.endswith(w):
            n = n[: -len(w)]
    return n.strip(" .")


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------
def die(msg, code=2):
    print(msg)
    sys.exit(code)


def fix_console():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


SAFETY = ("Education and tooling, not financial advice. Most intraday traders lose money. "
          "Nothing here places an order: you place every order yourself in your broker's app.")
