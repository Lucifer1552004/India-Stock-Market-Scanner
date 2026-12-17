"""india-budget: size the trade in rupees, inside your limits, charges included."""
import argparse
import datetime as dt
import json
import math

import common as C


def fresh_price(sym, now, max_age_min=15):
    p = C.tread("prices.json") or {}
    q = (p.get("prices") or {}).get(sym)
    if not q:
        return None, None
    try:
        t = dt.datetime.fromisoformat(q["as_of"])
    except Exception:
        return None, None
    if t.tzinfo is None:
        t = t.replace(tzinfo=C.IST)
    age = (now - t).total_seconds() / 60
    return (q["price"], age) if 0 <= age <= max_age_min else (None, age)


def size_plan(plan, cfg, now, limit_price=None, cash=None):
    """Returns (order, table, refusal)."""
    capital = C.need_capital(cfg)
    side = plan["side"]
    sgn = 1 if side == "long" else -1
    if plan.get("date") != now.date().isoformat():
        return None, None, "The plan is for %s, not today. Make a new plan." % plan.get("date")
    if side == "short" and not cfg.get("allow_short", True):
        return None, None, "Shorts are switched off (allow_short: false)."
    if plan["symbol"] in [b.upper() for b in cfg.get("blocked") or []]:
        return None, None, "%s is on your blocked list." % plan["symbol"]
    stop, target = plan["stop"], plan["target"]
    entry = plan["entry"]
    note = "the plan's entry"
    if limit_price:
        entry, note = float(limit_price), "your limit price"
    else:
        fp, age = fresh_price(plan["symbol"], now)
        if fp is not None and sgn * (fp - entry) > 0:
            entry, note = fp, "a fresh quote (%.0f min old), worse than the plan's entry" % age
    risk = abs(entry - stop)
    if sgn * (entry - stop) <= 0:
        return None, None, "The price Rs %.2f is already past the stop Rs %.2f." % (entry, stop)
    if sgn * (target - entry) <= 0:
        return None, None, "The price Rs %.2f is already past the target Rs %.2f: the move has happened." % (entry, target)
    max_loss = C.max_loss_per_trade(cfg)
    lev = max(1.0, float(cfg.get("leverage_x") or 1))
    buffer = capital * float(cfg.get("cash_buffer_pct") or 0) / 100
    avail = capital - buffer if cash is None else min(cash, capital - buffer)
    exp_cap = capital * lev * float(cfg.get("max_position_pct") or 100) / 100
    lim = []
    # max loss including round-trip charges at the stop
    def loss_at(q):
        bp, sp = (entry, stop) if side == "long" else (stop, entry)
        return q * risk + C.costs(q, bp, sp, cfg)["total"]
    q = int(max_loss // risk) if risk > 0 else 0
    while q > 0 and loss_at(q) > max_loss:
        q -= 1
    lim.append(("max loss", "%s / Rs %.2f a share, charges included" % (C.inr(max_loss, 0), risk), q))
    lim.append(("position cap", "%s x %gx x %s%% / Rs %.2f" % (C.inr(capital, 0), lev, cfg.get("max_position_pct"), entry),
                int(exp_cap // entry)))
    if cfg.get("max_order_inr"):
        lim.append(("max order", "%s / Rs %.2f" % (C.inr(cfg["max_order_inr"], 0), entry), int(float(cfg["max_order_inr"]) // entry)))
    lim.append(("margin", "(%s after the %s%% buffer) x %gx leverage / Rs %.2f" % (C.inr(avail, 0), cfg.get("cash_buffer_pct"), lev, entry),
                int(avail * lev // entry)))
    qty = min(x[2] for x in lim)
    decider = [x[0] for x in lim if x[2] == qty][0]
    table = [{"limit": n, "math": m, "shares": s, "decides": n == decider} for n, m, s in lim]
    if qty <= 0:
        return None, table, ("Zero shares fit: one share would lose Rs %.2f at the stop plus charges, over your %s max loss, "
                             "or the price is above what your capital allows." % (loss_at(1), C.inr(max_loss, 0)))
    value = qty * entry
    if value < float(cfg.get("min_order_inr") or 0):
        return None, table, "The order (%s) is under your minimum order %s." % (C.inr(value), C.inr(cfg["min_order_inr"]))
    bp, sp = (entry, target) if side == "long" else (target, entry)
    win_costs = C.costs(qty, bp, sp, cfg)["total"]
    reward_net = qty * abs(target - entry) - win_costs
    loss_net = loss_at(qty)
    rr_net = reward_net / loss_net if loss_net > 0 else 0
    if rr_net < float(cfg.get("min_reward_risk") or 0):
        return None, table, ("Reward:risk after charges is %.2f, under your minimum %s (target Rs %.2f, stop Rs %.2f, entry Rs %.2f)."
                             % (rr_net, cfg.get("min_reward_risk"), target, stop, entry))
    stop_costs = C.costs(qty, *((entry, stop) if side == "long" else (stop, entry)), cfg)
    order = {"symbol": plan["symbol"], "exchange": "NSE", "date": plan["date"],
             "side": "buy" if side == "long" else "sell", "position": side, "qty": qty,
             "product": "MIS", "order_type": "LIMIT" if limit_price else "MARKET",
             "limit_price": float(limit_price) if limit_price else None,
             "stop_loss": stop, "target": target, "closes": False,
             "why": "%s %s on %s: %d shares, decided by your %s limit (%d x Rs %.2f = %s at the stop, + %s charges)" %
                    ("opening-range breakout" if plan.get("setup") == "orb" else plan.get("setup", "setup"),
                     side, plan["symbol"], qty, decider, qty, risk, C.inr(qty * risk), C.inr(stop_costs["total"])),
             "plan": {"entry": entry, "entry_source": note, "stop": stop, "target": target,
                      "risk_per_share": round(risk, 2), "loss_at_stop": round(qty * risk, 2),
                      "charges_at_stop": stop_costs["total"], "max_loss": round(loss_net, 2),
                      "reward_at_target_net": round(reward_net, 2), "reward_risk_net": round(rr_net, 2),
                      "value": round(value, 2), "margin_needed": round(value / lev, 2), "leverage_x": lev,
                      "setup": plan.get("setup"), "entry_time": plan.get("entry_time"),
                      "flat_by": plan.get("flat_by"), "broker_square_off": plan.get("broker_square_off")}}
    return order, table, None


def show(order, table, cfg):
    p = order["plan"]
    print("Sizing %s %s (%s), entry Rs %.2f from %s:" % (order["symbol"], order["position"].upper(), order["product"], p["entry"], p["entry_source"]))
    for r in table:
        print("  %-13s %-62s %6d%s" % (r["limit"], r["math"], r["shares"], "  <- decides it" if r["decides"] else ""))
    print("%d shares = %s (margin about %s at %gx)." % (order["qty"], C.inr(p["value"]), C.inr(p["margin_needed"]), p["leverage_x"]))
    print("At the stop Rs %.2f: lose %s + %s charges = %s (your max %s)." %
          (p["stop"], C.inr(p["loss_at_stop"]), C.inr(p["charges_at_stop"]), C.inr(p["max_loss"]), C.inr(C.max_loss_per_trade(cfg), 0)))
    print("At the target Rs %.2f: %s after charges. Reward:risk after charges %.2f." % (p["target"], C.inr(p["reward_at_target_net"]), p["reward_risk_net"]))
    print("A target is a plan, not a forecast. A stop can fill worse than its price in a fast market.")


def main(argv):
    p = argparse.ArgumentParser(prog="idt.py size")
    p.add_argument("--plan"), p.add_argument("--limit", nargs="?", const="plan", default=None)
    p.add_argument("--now"), p.add_argument("--config")
    p.add_argument("--write", action="store_true"), p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    cfg = C.load_config(a.config)
    now = C.now_ist(a.now)
    plan = C.read_json(a.plan) if a.plan else C.tread("plan.json")
    if not plan:
        C.die("No trader/plan.json. Run:  python idt.py exit plan --write", 1)
    limit = None
    if a.limit:
        limit = plan["entry"] if a.limit == "plan" else float(a.limit)
    order, table, why = size_plan(plan, cfg, now, limit)
    if why and a.write:
        # never leave an older order lying around for the risk check to find
        C.twrite("orders.json", {"as_of": now.isoformat(), "orders": [], "refused": why})
    if why:
        if table and not a.json:
            for r in table:
                print("  %-13s %-62s %6d" % (r["limit"], r["math"], r["shares"]))
        C.die("NO ORDER: " + why, 1)
    if a.json:
        print(json.dumps({"order": order, "limits": table}, indent=2))
    else:
        show(order, table, cfg)
    if a.write:
        C.twrite("orders.json", {"as_of": now.isoformat(), "orders": [order]})
        if not a.json:
            print("Wrote %s. Next: python idt.py risk" % C.path("orders.json"))
    return 0
