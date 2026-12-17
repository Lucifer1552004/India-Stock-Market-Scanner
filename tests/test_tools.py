"""Offline tests on real NSE data saved from Yahoo Finance and NSE (Nov 2026).

    python -m unittest discover -s tests -v
"""
import contextlib
import datetime as dt
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
FX = os.path.join(HERE, "fixtures")
sys.path.insert(0, os.path.join(HERE, "..", "india-day-trader", "tools"))

import common as C  # noqa: E402
import deals  # noqa: E402
import entry  # noqa: E402
import exit as exitp  # noqa: E402
import news  # noqa: E402
import results  # noqa: E402
import risk  # noqa: E402
import scan  # noqa: E402
import size  # noqa: E402
import slip  # noqa: E402
import timemachine as tm  # noqa: E402

REL = os.path.join(FX, "RELIANCE-60d5m.json.gz")


def run(mod, argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            rc = mod.main(argv)
        except SystemExit as e:
            rc = e.code
    return rc, buf.getvalue()


class Home(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        os.environ["IDT_HOME"] = self.dir
        C.write_json(os.path.join(self.dir, "config.json"), {"capital_inr": 100000})

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)
        os.environ.pop("IDT_HOME", None)


class TestCommon(unittest.TestCase):
    def test_holidays_2026(self):
        self.assertEqual(len(C.HOLIDAYS[2026]), 15)
        self.assertFalse(C.is_trading_day(dt.date(2026, 11, 24)))      # Guru Nanak Jayanti
        self.assertTrue(C.is_trading_day(dt.date(2026, 11, 25)))
        self.assertEqual(C.next_trading_day(dt.date(2026, 12, 24)), dt.date(2026, 12, 28))

    def test_phases(self):
        f = lambda s: C.market_phase(C.now_ist(s))[0]
        self.assertEqual(f("2026-11-25 08:59"), "before")
        self.assertEqual(f("2026-11-25 09:05"), "pre-open")
        self.assertEqual(f("2026-11-25 09:15"), "open")
        self.assertEqual(f("2026-11-25 15:45"), "post-close")
        self.assertEqual(f("2026-11-28 11:00"), "weekend")
        self.assertEqual(f("2026-11-08 18:00"), "muhurat")

    def test_ticks(self):
        self.assertEqual(C.tick_for(11.69), 0.01)
        self.assertEqual(C.tick_for(817.8), 0.05)
        self.assertEqual(C.tick_for(1342.8), 0.10)
        self.assertEqual(C.round_tick(1335.75, 0.10, "down"), 1335.7)
        self.assertEqual(C.round_tick(1360.95, 0.10, "up"), 1361.0)

    def test_inr(self):
        self.assertEqual(C.inr(12345678.9), "Rs 1,23,45,678.90")
        self.assertEqual(C.inr(-554.4), "-Rs 554.40")

    def test_costs(self):
        c = C.costs(67, 1342.8, 1335.7)
        self.assertEqual(c["brokerage"], 40.0)   # Rs 20 cap per order
        self.assertEqual(c["stt"], 22.0)         # 0.025% of the sell side, rounded
        self.assertEqual(c["stamp"], 3.0)        # 0.003% of the buy side, rounded
        self.assertAlmostEqual(c["total"], 78.70, places=2)


class TestEntryExit(unittest.TestCase):
    def setUp(self):
        self.bars = C.chart("RELIANCE", offline=REL)["bars"]
        self.cfg = C.load_config(os.path.join(FX, "nonexistent.json"))

    def test_waiting_then_long(self):
        r = entry.evaluate(self.bars, C.now_ist("2026-11-11 09:32"), self.cfg)
        self.assertEqual(r["status"], "WAITING")
        r = entry.evaluate(self.bars, C.now_ist("2026-11-11 09:36"), self.cfg)
        self.assertEqual((r["status"], r["side"], r["trigger_time"], r["price"]), ("TRIGGERED", "long", "09:35", 1342.8))
        self.assertEqual((r["or_low"], r["or_high"]), (1330.6, 1340.9))

    def test_short(self):
        r = entry.evaluate(self.bars, C.now_ist("2026-11-19 09:36"), self.cfg)
        self.assertEqual((r["side"], r["price"]), ("short", 1355.0))

    def test_forming_and_closed(self):
        self.assertEqual(entry.evaluate(self.bars, C.now_ist("2026-11-11 09:25"), self.cfg)["status"], "FORMING")
        self.assertEqual(entry.evaluate(self.bars, C.now_ist("2026-11-24 10:00"), self.cfg)["status"], "CLOSED")

    def test_plan_long(self):
        r = entry.evaluate(self.bars, C.now_ist("2026-11-11 09:36"), self.cfg)
        r["symbol"] = "RELIANCE"
        plan, err = exitp.make_plan(r, self.cfg)
        self.assertIsNone(err)
        self.assertEqual((plan["stop"], plan["target"], plan["risk_per_share"]), (1335.7, 1357.0, 7.1))

    def test_plan_short_and_refusals(self):
        r = entry.evaluate(self.bars, C.now_ist("2026-11-19 09:36"), self.cfg)
        r["symbol"] = "RELIANCE"
        plan, err = exitp.make_plan(r, self.cfg, target_rule="1.5R")
        self.assertEqual((plan["stop"], plan["target"]), (1361.0, 1346.0))
        _, err = exitp.make_plan(dict(r, side="long"), self.cfg, stop_rule="price:1400")
        self.assertIn("wrong side", err)
        _, err = exitp.make_plan(r, self.cfg, stop_rule="pct:0.01")
        self.assertIn("too tight", err)


class TestTimeMachine(Home):
    def test_long_replay_is_repeatable(self):
        plan = {"symbol": "RELIANCE", "date": "2026-11-11", "side": "long", "setup": "orb", "entry": 1342.8,
                "entry_time": "09:35", "stop": 1335.7, "stop_rule": "or-mid", "target": 1357.0, "target_r": 2.0,
                "flat_by": "15:10", "or_minutes": 15}
        C.twrite("plan.json", plan)
        rc, out = run(tm, ["run", "--offline", REL, "--json"])
        d = json.loads(out)
        self.assertEqual(d["sessions"], 49)
        self.assertEqual((round(d["mc"]["target"], 1), round(d["mc"]["stop"], 1)), (24.5, 58.8))
        self.assertEqual((d["history"]["fired"], d["history"]["target"], d["history"]["stop"]), (26, 7, 11))
        self.assertTrue(d["verdict"][0].startswith("Close to break-even"))


class TestSizeRiskSlip(Home):
    def plan(self, day="2026-11-11"):
        return {"symbol": "RELIANCE", "date": day, "side": "long", "setup": "orb", "entry": 1342.8, "entry_time": "09:35",
                "stop": 1335.7, "target": 1357.0, "target_r": 2.0, "flat_by": "15:10", "broker_square_off": "15:20"}

    def test_size_pass_and_slip(self):
        C.twrite("plan.json", self.plan())
        rc, out = run(size, ["--write", "--now", "2026-11-11 09:36"])
        self.assertEqual(rc, 0, out)
        o = C.tread("orders.json")["orders"][0]
        self.assertEqual((o["qty"], o["side"], o["product"]), (67, "buy", "MIS"))  # margin decides at 1x
        rc, out = run(risk, ["--now", "2026-11-11 09:36"])
        self.assertEqual(rc, 0, out)
        rc, out = run(slip, ["show", "--now", "2026-11-11 09:36"])
        self.assertIn("READY", out)
        self.assertIn("SL-M, trigger Rs 1335.70", out)

    def test_leverage_lets_max_loss_decide(self):
        C.write_json(os.path.join(self.dir, "config.json"), {"capital_inr": 100000, "leverage_x": 5})
        C.twrite("plan.json", self.plan())
        rc, out = run(size, ["--json", "--now", "2026-11-11 09:36"])
        d = json.loads(out)
        self.assertEqual(d["order"]["qty"], 125)
        self.assertTrue([r for r in d["limits"] if r["decides"]][0]["limit"] == "max loss")

    def test_blocks(self):
        C.twrite("plan.json", self.plan())
        run(size, ["--write", "--now", "2026-11-11 09:36"])
        rc, out = run(risk, ["--now", "2026-11-11 09:20"])
        self.assertIn("no new entries before 09:30", out)
        rc, out = run(risk, ["--now", "2026-11-12 10:00"])
        self.assertIn("made for 2026-11-11, not today", out)
        rc, out = run(risk, ["--now", "2026-11-11 15:00"])
        self.assertIn("no new entries after 14:45", out)

    def test_refusal_clears_old_orders(self):
        C.twrite("plan.json", self.plan())
        run(size, ["--write", "--now", "2026-11-11 09:36"])
        p = self.plan()
        p["target"] = 1344.0  # reward:risk far too small
        C.twrite("plan.json", p)
        rc, out = run(size, ["--write", "--now", "2026-11-11 09:40"])
        self.assertEqual(rc, 1)
        self.assertEqual(C.tread("orders.json")["orders"], [])

    def test_journal_duplicate_and_exit_never_blocked(self):
        C.twrite("plan.json", self.plan())
        run(size, ["--write", "--now", "2026-11-11 09:36"])
        run(risk, ["--now", "2026-11-11 09:36"])
        run(slip, ["took", "--price", "1343.1", "--now", "2026-11-11 09:37"])
        rc, out = run(risk, ["--now", "2026-11-11 09:40"])
        self.assertIn("duplicate", out)
        run(slip, ["flatten", "--now", "2026-11-11 15:10"])
        rc, out = run(risk, ["--now", "2026-11-11 15:10"])
        self.assertEqual(rc, 0, out)  # after the entry window, but it only gets you out
        run(slip, ["exit", "--symbol", "RELIANCE", "--price", "1357", "--reason", "target", "--now", "2026-11-11 15:11"])
        rc, out = run(slip, ["log", "--now", "2026-11-11 15:30"])
        self.assertIn("+1.88R", out)


class TestScanNewsDeals(Home):
    def test_universe(self):
        rc, out = run(scan, ["universe", "--offline", FX])
        self.assertIn("47 EQ-series", out)
        u = C.load_universe()
        self.assertEqual(u["RELIANCE"]["band"], "No Band")
        self.assertNotIn("21STCENMGM", u)  # BE series: no intraday

    def test_orb_scan(self):
        d = tempfile.mkdtemp()
        shutil.copy(REL, os.path.join(d, "RELIANCE.json.gz"))
        for f in os.listdir(os.path.join(FX, "charts60d")):
            shutil.copy(os.path.join(FX, "charts60d", f), d)
        rc, out = run(scan, ["orb", "--offline", d, "--symbols", "RELIANCE,TCS,HDFCBANK,SBIN,INFY,ICICIBANK",
                             "--now", "2026-11-11 10:00", "--json", "--no-write"])
        hits = {h["symbol"]: h for h in json.loads(out)["hits"]}
        self.assertEqual((hits["RELIANCE"]["time"], hits["RELIANCE"]["price"]), ("09:35", 1342.8))
        shutil.rmtree(d)

    def test_daily_setups(self):
        closes = [100 + i * 0.1 for i in range(40)] + [110]
        names = [h[0] for h in scan.daily_setups(closes)]
        self.assertIn("breakout_20d", names)

    def test_bulk_block(self):
        rows = deals.read_csv(None, os.path.join(FX, "block.csv"))
        self.assertEqual(rows[0]["symbol"], "LENSKART")
        self.assertAlmostEqual(max(r["value_cr"] for r in rows), 835.22, places=2)

    def test_insider_xml(self):
        r = deals.insider_xml(C.read_text(os.path.join(FX, "it.xml"), True))
        self.assertEqual((r["symbol"], r["type"], r["qty"], r["mode"]), ("RELTD", "Buy", 70000, "ESOP"))

    def test_news_tags_and_match(self):
        self.assertIn("results", news.tags_for("Reliance Q2 FY27 profit rises"))
        self.assertIn("capital", news.tags_for("Bajaj Finance allots NCDs"))
        self.assertEqual(news.match_company("Reliance Industries Limited", {"RELIANCE": "reliance industries"}), ["RELIANCE"])

    def test_results(self):
        self.assertEqual(results.fy_label("2026-09-30"), "Q2 FY27")
        self.assertEqual(results.fy_label("2027-03-31"), "Q4 FY27")
        q = results.fetch_quarters("RELIANCE", FX)
        self.assertIn("2026-09-30", q)


if __name__ == "__main__":
    unittest.main()
