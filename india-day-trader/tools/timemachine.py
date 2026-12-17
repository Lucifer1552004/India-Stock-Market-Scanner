"""india-timemachine: replay the rest of the session 10,000 times from the stock's own
recent 5-minute NSE bars, and re-run the same rule on every past session."""
import argparse
import datetime as dt
import json
import random

import common as C


def bar_index(t):
    base = dt.datetime.combine(dt.date(2000, 1, 1), C.OPEN)
    x = dt.datetime.combine(dt.date(2000, 1, 1), t)
    return int((x - base).total_seconds() // 300)


def coverage(bs):
    """How many bars from 09:15 on, with no gap."""
    n = 0
    for b in bs:
        if bar_index(b["t"].time()) != n:
            break
        n += 1
    return n


def full_sessions(bars, before_date, need):
    """Past sessions with every 5-minute bar from 09:15 up to bar index `need` (exclusive).
    Yahoo's NSE bars usually stop at 15:15 or 15:20, so a session rarely has all 75."""
    out = {}
    for d, bs in C.sessions(bars, 5).items():
        if d >= before_date:
            continue
        if coverage(bs) >= need:
            out[d] = bs[:need]
    return out


def build_pool(sess):
    """pool[i] = list of (o,h,l,c) ratios to the previous bar's close, for bar index i."""
    pool = [[] for _ in range(C.BARS_5M)]  # indices past the data stay empty
    for d, bs in sess.items():
        for i in range(1, len(bs)):
            pc = bs[i - 1]["c"]
            b = bs[i]
            pool[i].append((b["o"] / pc, b["h"] / pc, b["l"] / pc, b["c"] / pc))
    return pool


def outcome_walk(path_bars, side, stop, target):
    """path_bars: iterable of (o,h,l,c). Stop is checked first. Returns ('target'|'stop'|'neither', last_close)."""
    last = None
    for o, h, l, c in path_bars:
        last = c
        if side == "long":
            if l <= stop:
                return "stop", c
            if h >= target:
                return "target", c
        else:
            if h >= stop:
                return "stop", c
            if l <= target:
                return "target", c
    return "neither", last


def simulate(plan, pool, start_idx, end_idx, n, seed, window):
    rng = random.Random(seed)
    e, stop, target, side = plan["entry"], plan["stop"], plan["target"], plan["side"]
    risk = abs(e - stop)
    sgn = 1 if side == "long" else -1
    counts = {"target": 0, "stop": 0, "neither": 0}
    green, rsum, finals = 0, 0.0, []
    for _ in range(n):
        price = e
        res, fin = "neither", None
        for i in range(start_idx, end_idx):
            lo_i, hi_i = max(1, i - window), min(end_idx - 1, i + window)
            j = rng.randint(lo_i, hi_i)
            o, h, l, c = rng.choice(pool[j])
            bo, bh, bl, bc = price * o, price * h, price * l, price * c
            price = bc
            if res == "neither":
                if side == "long":
                    if bl <= stop:
                        res = "stop"
                    elif bh >= target:
                        res = "target"
                else:
                    if bh >= stop:
                        res = "stop"
                    elif bl <= target:
                        res = "target"
                if res != "neither":
                    break
        fin = price
        counts[res] += 1
        if res == "target":
            r = abs(target - e) / risk
            green += 1
        elif res == "stop":
            r = -1.0
        else:
            r = sgn * (fin - e) / risk
            if sgn * (fin - e) > 0:
                green += 1
        rsum += r
        finals.append(fin)
    finals.sort()
    pct = lambda q: finals[min(len(finals) - 1, int(q * len(finals)))]
    return {"n": n, "seed": seed, "target": counts["target"] / n * 100, "stop": counts["stop"] / n * 100,
            "neither": counts["neither"] / n * 100, "green": green / n * 100, "avg_r": rsum / n,
            "median": pct(0.5), "p5": pct(0.05), "p95": pct(0.95)}


def stop_for(rule, side, e, hi, lo, bars_so_far, tick):
    sgn = 1 if side == "long" else -1
    if rule == "or-mid":
        raw = (hi + lo) / 2
    elif rule in ("or-far", "or-low", "or-high"):
        raw = lo if side == "long" else hi
    elif rule.startswith("pct:"):
        raw = e * (1 - sgn * float(rule[4:]) / 100)
    elif rule.startswith("atr:"):
        v, _ = C.atr(bars_so_far, 14)
        raw = e - sgn * float(rule[4:]) * v
    else:
        return None
    return C.round_tick(raw, tick, "down" if side == "long" else "up")


def history(plan, sess, end_idx, cfg):
    """Same opening-range rule on each past full session."""
    if plan.get("setup") != "orb":
        return None
    rule = plan["stop_rule"]
    if rule.startswith("price:"):
        dist = abs(plan["entry"] - plan["stop"]) / plan["entry"] * 100
        rule = "pct:%.4f" % dist
    k = max(1, int(plan.get("or_minutes") or 15) // 5)
    r_mult = plan["target_r"]
    after = C.hm(cfg.get("no_entries_after") or "15:30")
    res = {"sessions": len(sess), "fired": 0, "target": 0, "stop": 0, "neither": 0, "r_sum": 0.0}
    for d, bs in sess.items():
        hi, lo = max(b["h"] for b in bs[:k]), min(b["l"] for b in bs[:k])
        for i in range(k, min(end_idx, len(bs))):
            b = bs[i]
            close_t = (dt.datetime.combine(d, b["t"].time()) + dt.timedelta(minutes=5)).time()
            if close_t > after:
                break
            hit = (plan["side"] == "long" and b["c"] > hi) or (plan["side"] == "short" and b["c"] < lo)
            if not hit:
                continue
            e = b["c"]
            tick = C.tick_for(e, cfg)
            stop = stop_for(rule, plan["side"], e, hi, lo, bs[: i + 1], tick)
            if stop is None or abs(e - stop) < e * 0.001 or (plan["side"] == "long") != (stop < e):
                break
            risk = abs(e - stop)
            sgn = 1 if plan["side"] == "long" else -1
            target = e + sgn * r_mult * risk
            out, last = outcome_walk(((x["o"], x["h"], x["l"], x["c"]) for x in bs[i + 1:end_idx]),
                                     plan["side"], stop, target)
            res["fired"] += 1
            res[out] += 1
            if out == "target":
                res["r_sum"] += r_mult
            elif out == "stop":
                res["r_sum"] -= 1
            else:
                last = last if last is not None else e
                res["r_sum"] += sgn * (last - e) / risk
            break
    res["avg_r"] = res["r_sum"] / res["fired"] if res["fired"] else None
    return res


def verdict(mc, r_mult):
    sided = mc["target"] + mc["stop"]
    lines = []
    if sided <= 0:
        return ["Every replay hit neither side: the close decides it."]
    share = mc["target"] / sided * 100
    need = 100 / (1 + r_mult)
    gap = share - need
    tag = "target first %.1f %% vs stop first %.1f %%" % (mc["target"], mc["stop"])
    if abs(gap) < 5:
        lines.append(("Close to a coin flip: " if abs(r_mult - 1) < 1e-6 else "Close to break-even: ") + tag + ".")
    elif abs(gap) < 15:
        lines.append(("Leans toward the target: " if gap > 0 else "Leans toward the stop: ") + tag + ".")
    else:
        lines.append(("Strongly toward the target: " if gap > 0 else "Strongly toward the stop: ") + tag + ".")
    if abs(r_mult - 1) > 1e-6:
        lines.append("At %.2gR the target must come first in %.0f %% of the replays that hit a side; it did in %.1f %%."
                     % (r_mult, need, share))
    if mc["neither"] > 40:
        lines.append("%.1f %% of the replays hit neither by the end; the price then decides those." % mc["neither"])
    if (gap > 5 and mc["avg_r"] < 0) or (gap < -5 and mc["avg_r"] > 0):
        lines.append("Average R is %+.3f, against the lean, because of the replays that hit neither." % mc["avg_r"])
    return lines


def main(argv):
    p = argparse.ArgumentParser(prog="idt.py timemachine")
    p.add_argument("mode", choices=["run"])
    p.add_argument("--plan")
    p.add_argument("--symbol"), p.add_argument("--date"), p.add_argument("--side", choices=["long", "short"])
    p.add_argument("--entry", type=float), p.add_argument("--stop", type=float), p.add_argument("--target", type=float)
    p.add_argument("--entry-time", help="bar CLOSE time of the entry, e.g. 09:45")
    p.add_argument("--until", help="end each replay at this time (default: your flat-by time)")
    p.add_argument("--replays", type=int, default=10000), p.add_argument("--seed", type=int, default=19)
    p.add_argument("--window", type=int, default=2)
    p.add_argument("--now"), p.add_argument("--offline"), p.add_argument("--config")
    p.add_argument("--write", action="store_true"), p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    cfg = C.load_config(a.config)
    plan = C.read_json(a.plan) if a.plan else (None if a.symbol else C.tread("plan.json"))
    if plan is None:
        if not all([a.symbol, a.side, a.entry, a.stop, a.target, a.entry_time]):
            C.die("No trader/plan.json. Run the exit planner, or pass --symbol --side --entry --stop --target --entry-time.", 1)
        e = a.entry
        plan = {"symbol": C.plain(a.symbol), "side": a.side, "entry": e, "stop": a.stop, "target": a.target,
                "entry_time": a.entry_time, "date": a.date or C.now_ist(a.now).date().isoformat(),
                "setup": "level", "stop_rule": "price:%s" % a.stop,
                "target_r": round(abs(a.target - e) / abs(e - a.stop), 2), "flat_by": cfg.get("flat_by")}
    day = dt.date.fromisoformat(plan["date"])
    try:
        ch = C.chart(plan["symbol"], "60d", "5m", offline=a.offline)
    except C.FetchError as e:
        C.die("No data: %s" % e, 1)
    et = C.hm(plan["entry_time"]) if plan.get("entry_time") else None
    if et is None:
        C.die("The plan has no entry time.", 1)
    start_idx = bar_index(et)  # the first bar that STARTS at the entry bar's close time
    until = C.hm(a.until or plan.get("flat_by") or "15:30")
    end_idx = min(C.BARS_5M, bar_index(until) if until < C.CLOSE else C.BARS_5M)
    past = [bs for d, bs in C.sessions(ch["bars"], 5).items() if d < day]
    covs = sorted((coverage(bs) for bs in past), reverse=True)
    cut_note = ""
    if len(covs) >= 20 and covs[19] < end_idx:
        end_idx = covs[19]
        until = (dt.datetime.combine(day, C.OPEN) + dt.timedelta(minutes=5 * end_idx)).time()
        cut_note = " (Yahoo's bars stop early, so replays end at %s)" % C.fmt_hm(until)
    sess = full_sessions(ch["bars"], day, end_idx)
    if len(sess) < 20:
        C.die("Only %d complete past sessions in the last 60 days (need 20). Not enough for a fair replay." % len(sess), 1)
    if start_idx >= end_idx:
        C.die("The entry time is at or after the end time: nothing left to replay.", 1)
    if (plan["side"] == "long" and not plan["stop"] < plan["entry"] < plan["target"]) or \
       (plan["side"] == "short" and not plan["target"] < plan["entry"] < plan["stop"]):
        C.die("The plan does not make sense: check the stop and target sides.", 1)
    pool = build_pool(sess)
    mc = simulate(plan, pool, start_idx, end_idx, a.replays, a.seed, a.window)
    hist = history(plan, sess, end_idx, cfg)
    v = verdict(mc, plan["target_r"])
    out = {"plan": plan, "mc": mc, "history": hist, "verdict": v, "sessions": len(sess)}
    end_label = (C.fmt_hm(until) if end_idx < C.BARS_5M else "15:30") + cut_note
    if a.json:
        print(json.dumps(out, indent=2, default=str))
    else:
        print("%s %s, entry Rs %.2f at %s, stop Rs %.2f, target Rs %.2f (%sR)." %
              (plan["symbol"], plan["side"].upper(), plan["entry"], plan["entry_time"], plan["stop"], plan["target"], plan["target_r"]))
        print("%s replays of the rest of the session, %s to %s IST (%d five-minute bars), seed %d, pool of %d full sessions." %
              ("{:,}".format(mc["n"]), plan["entry_time"], end_label, end_idx - start_idx, mc["seed"], len(sess)))
        print("  target first  %5.1f %%" % mc["target"])
        print("  stop first    %5.1f %%" % mc["stop"])
        print("  neither       %5.1f %%   still open at %s" % (mc["neither"], end_label))
        print("  green         %5.1f %%   target first, or in profit at %s" % (mc["green"], end_label))
        print("  Price at %s: median %.2f, 90 %% of replays between %.2f and %.2f." % (end_label, mc["median"], mc["p5"], mc["p95"]))
        print("  Average R: %+.3f (before charges)" % mc["avg_r"])
        if hist:
            print("History: the same rule on each of those %d real sessions fired %d times: %d target, %d stop, %d neither.%s" %
                  (hist["sessions"], hist["fired"], hist["target"], hist["stop"], hist["neither"],
                   " Average R %+.3f." % hist["avg_r"] if hist["avg_r"] is not None else ""))
        else:
            print("History: only for opening-range plans.")
        for line in v:
            print(line)
        print("A simulation built from the last 60 days, not a prediction. Results, news and circuits can do what those days never did.")
    if a.write:
        C.twrite("timemachine.json", out)
    return 0
