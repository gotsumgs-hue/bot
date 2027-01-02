"""Run with:  python -m unittest discover tests"""
import io
import json
import os
import sys
import tempfile
import time
import unittest
import zipfile
from datetime import datetime
from pathlib import Path
from unittest import mock

import launch
from bot import account, clock, feeds, model as M, moon, server, stats
from bot.engine import Engine, Refused
from bot.store import Store

GUARD = {"allow_live": False, "start_balance_usd": 100.0, "max_notional_usd": 25.0, "max_daily_loss_usd": 5.0,
         "max_orders_per_day": 6, "cooldown_minutes": 20}
T0 = 1798797600                     # a round start for both 5m and 15m


class Fake:
    """Market under the test's full control."""
    name, official_line = "Fake", False

    def __init__(self):
        self.t, self.px, self.result, self.down = T0 - 400, 47000.0, None, False
        self.bids, self.asks, self.id = [(0.80, 500)], [(0.81, 500)], 0

    def now(self): return self.t
    def candles(self): return []
    def market(self, tf, start): return {"slug": f"{tf}-{start}", "fee": None}
    def outcome(self, m): return self.result

    def trades(self, n=100):
        if self.down: raise RuntimeError("offline")
        self.id += 1
        return [(self.id, self.t, self.px, 1.0, 1)]

    def book(self, m):
        if self.down: raise RuntimeError("offline")
        return feeds.make_book(self.bids, self.asks, self.t)


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.m = Fake()
        self.e = self.make()
        self.e.set_mode("strict")
        self.e.save_cfg(bot_on=False, auto_exit={"on": True, "trail": 10, "take": 12, "lead": 3})

    def make(self):
        return Engine(Store(Path(self.dir.name) / "t.db"), self.m, self.m, GUARD, self.m.now, logs=Path(self.dir.name) / "logs")

    def log_rows(self, name):
        return [json.loads(x) for x in (Path(self.dir.name) / "logs" / name).read_text().splitlines()]

    def tearDown(self):
        self.e.pool.shutdown()
        self.e.db.c.close()
        self.dir.cleanup()

    def to(self, t, drift=0.0):
        while self.m.t < t:
            self.m.t += 1
            self.m.px += drift + (3 if self.m.t % 2 else -3)
            self.e.step()

    def trade(self, i=-1):
        return self.e.db.q("SELECT * FROM trades ORDER BY id")[i]


class Money(Base):
    def test_win_and_loss_add_up(self):
        for result, sign in (("up", 1), ("down", -1)):
            self.m.result = None
            self.to(self.m.t + 20 if sign > 0 else self.m.t + 1)
            self.e.buy("5m", "up", 3)
            t = self.trade()
            self.assertAlmostEqual(t["cost"] + t["fee_in"], 3, 6)
            self.assertAlmostEqual(t["fee_in"], t["qty"] * 0.11 * .81 * .19, 6)
            before = self.e.cash()
            self.m.result = result
            self.to(t["start"] + 306)
            t = self.trade()
            self.assertEqual(t["status"], "closed")
            self.assertAlmostEqual(t["pnl"], (t["qty"] if sign > 0 else 0) - 3, 6)
            self.assertAlmostEqual(self.e.cash(), before + (t["qty"] if sign > 0 else 0), 6)
            self.assertAlmostEqual(t["pnl"], t["hold_pnl"], 6)

    def test_order_walks_the_book_and_respects_price_cap(self):
        self.to(T0 + 5)
        self.m.asks = [(0.50, 2), (0.52, 2), (0.60, 500)]
        self.e.buy("5m", "up", 5)
        t = self.trade()
        self.assertAlmostEqual(t["qty"], 4)
        self.assertAlmostEqual(t["entry"], 0.51)

    def test_down_price_is_mirror_of_up(self):
        b = feeds.make_book([(0.80, 5)], [(0.83, 7)], 0)
        self.assertEqual(b["down"], {"bids": [[0.17, 7.0]], "asks": [[0.2, 5.0]]})

    def test_partial_sell_then_settle(self):
        self.to(T0 + 5)
        self.e.buy("5m", "up", 4)
        q = self.trade()["qty"]
        self.e.sell(1, "half", frac=0.5)
        self.assertAlmostEqual(self.trade()["rem"], q / 2)
        self.m.result = "down"
        self.to(T0 + 306)
        self.assertAlmostEqual(self.trade()["pnl"], q / 2 * .80 - q / 2 * .11 * .8 * .2 - 4, 6)

    def test_result_is_never_guessed(self):
        self.to(T0 + 5)
        self.e.buy("5m", "up", 3)
        self.to(T0 + 420)
        self.assertEqual(self.trade()["status"], "open")
        with self.assertRaises(Refused):
            self.e.sell(1, "late")


    def test_old_prices_are_refused(self):
        self.to(T0 + 5)
        live = self.m.book
        self.m.book = lambda m: {**live(m), "ts": self.m.t - 20}
        with self.assertRaises(Refused):
            self.e.buy("5m", "up", 3)


class Guardrails(Base):
    def test_daily_loss_counts_open_trades_and_survives_restart(self):
        self.to(T0 + 5)
        self.e.buy("5m", "up", 1000)
        self.assertAlmostEqual(self.trade()["cost"] + self.trade()["fee_in"], 5, 5)
        with self.assertRaises(Refused):
            self.e.buy("15m", "up", 2)
        self.m.result = "down"
        self.to(T0 + 306)
        self.assertAlmostEqual(self.e.day_pnl(self.m.t), -5, 5)
        e2 = self.make()
        self.assertEqual(e2.room("bot", self.m.t)[0], 0)
        self.assertGreater(e2.room("you", self.m.t + 86400)[0], 0)
        e2.pool.shutdown(); e2.db.c.close()

    def test_bot_cap_and_cooldown(self):
        self.to(T0 + 5)
        self.e.buy("5m", "up", 1.5, "bot")
        self.assertIn("Cooldown", self.e.room("bot", self.m.t)[1])
        self.assertEqual(self.e.room("bot", self.m.t + 1201)[1], "")
        for _ in range(5):
            self.e.db.insert("trades", source="bot", status="closed", ts_open=self.m.t, day_open=clock.et_day(self.m.t),
                             cost=0, fee_in=0, pnl=0, day="x", market="{}", tf="5m", start=T0, slug="z", outcome="up")
        self.assertIn("cap", self.e.room("bot", self.m.t + 1201)[1])

    def test_kill_sells_and_blocks(self):
        self.to(T0 + 5)
        self.e.buy("5m", "up", 2)
        self.e.place_limit("5m", "up", 0.5, 1)
        self.e.kill(True)
        self.assertEqual(self.trade()["status"], "closed")
        self.assertEqual(self.e.db.q("SELECT * FROM orders WHERE status='working'"), [])
        with self.assertRaises(Refused):
            self.e.buy("5m", "up", 2)

    def test_live_flag_refuses_to_start(self):
        with self.assertRaises(SystemExit):
            Engine(self.e.db, self.m, self.m, {**GUARD, "allow_live": True})


class TradeGarageContract(Base):
    """The routes and files named in the handoff document."""

    def submit(self, **kw):
        return server.submit(self.e, {"symbol": "BTC-UPDOWN-5M", "side": "up", "notional_usd": 2, "dry_run": False, **kw})

    def test_dry_run_is_honoured_both_ways(self):
        self.to(T0 + 5)
        self.assertEqual(self.submit(dry_run=True)["status"], "DRY_RUN_APPROVED")
        self.assertFalse(self.e.cfg["dry_run"])
        self.e.save_cfg(dry_run=True)
        self.assertEqual(self.submit()["status"], "DRY_RUN_APPROVED")
        self.assertEqual(self.e.db.q("SELECT * FROM trades"), [])
        self.e.save_cfg(dry_run=False)
        self.assertEqual(self.submit()["status"], "SUBMITTED_PAPER")

    def test_files(self):
        self.to(T0 + 5)
        self.submit()
        self.assertEqual(self.submit(notional_usd=50)["status"], "SUBMITTED_PAPER")
        r = self.submit()
        self.assertEqual(r["status"], "BLOCKED_GUARDRAIL")
        self.assertEqual([x["status"] for x in self.log_rows("paper_order_audit.jsonl")], ["SUBMITTED_PAPER"] * 2 + ["BLOCKED_GUARDRAIL"])
        st = json.loads((Path(self.dir.name) / "logs" / "guardrail_state.json").read_text())
        self.assertIn("BTC-UPDOWN-5M", st["last_order_by_symbol"])
        self.m.result = "up"
        self.to(T0 + 306)
        o = self.log_rows("trade_outcomes.jsonl")
        self.assertEqual([x["win"] for x in o], [True, True])
        self.assertAlmostEqual(o[0]["realized_pnl"], self.e.db.one("SELECT pnl FROM trades WHERE id=?", o[0]["trade_id"])["pnl"], 3)

    def test_alpaca_symbol_is_not_silently_remapped(self):
        self.assertEqual(self.submit(symbol="BTC/USD", side="buy")["status"], "REJECTED")

    def test_guard_status(self):
        g = server.guard_status(self.e)
        self.assertEqual((g["allow_live"], g["max_notional_usd"], g["orders"]), (False, 25.0, 0))

    def test_bot_dry_run_logs_once_a_round(self):
        self.to(T0)
        self.e.save_cfg(bot_on=True, dry_run=True)
        self.m.bids, self.m.asks = [(0.79, 500)], [(0.80, 500)]
        self.to(T0 + 299, drift=0.6)
        self.assertEqual(len(self.e.db.q("SELECT * FROM events WHERE kind='dry' AND tf='5m'")), 1)

    def test_daily_calendar_file(self):
        t = 1798865700                                   # 11:55 PM Eastern
        self.assertEqual(clock.et(t).strftime("%H:%M"), "23:55")
        self.e.daily_task(t - 60)
        self.assertFalse((Path(self.dir.name) / "logs" / "daily_calendar.json").exists())
        self.e.daily_task(t)
        self.e.daily_task(t + 5)
        self.assertEqual(len(self.e.db.q("SELECT * FROM events WHERE kind='calendar'")), 1)


class Bot(Base):
    def test_takes_a_good_setup_once_and_scores_the_round(self):
        self.to(T0)
        self.e.save_cfg(bot_on=True)
        self.m.bids, self.m.asks = [(0.79, 500)], [(0.80, 500)]
        self.m.result = "up"
        self.to(T0 + 306, drift=0.6)
        bot = self.e.db.q("SELECT * FROM trades WHERE source='bot' AND tf='5m'")
        self.assertEqual(len(bot), 1)
        self.assertEqual((bot[0]["side"], bot[0]["status"]), ("up", "closed"))
        r = self.e.db.one("SELECT * FROM rounds WHERE tf='5m' AND start=?", T0)
        self.assertEqual(r["outcome"], "up")
        self.assertIsNotNone(r["snap"])
        self.assertEqual(self.e.n, self.e.db.val("SELECT COUNT(*) FROM rounds WHERE snap IS NOT NULL AND outcome IS NOT NULL"))

    def test_no_trade_when_price_leaves_no_edge(self):
        self.e.save_cfg(bot_on=True)
        self.m.bids, self.m.asks = [(0.97, 500)], [(0.98, 500)]
        self.to(T0 + 300, drift=0.6)
        self.assertEqual(self.e.db.q("SELECT * FROM trades"), [])

    def test_no_trade_on_dead_feed(self):
        self.to(T0 + 1)
        self.e.save_cfg(bot_on=True)
        self.to(T0 + 170, drift=0.6)
        self.m.down = True
        self.to(T0 + 299)
        self.assertEqual(self.e.db.q("SELECT * FROM trades"), [])
        self.assertTrue(self.e.errors)

    def test_exits(self):
        for name, val, bid in (("stop", 30, .25), ("take", 90, .92), ("trail", 10, .68)):
            self.to(self.m.t + 2)
            self.m.bids, self.m.asks = [(0.80, 500)], [(0.81, 500)]
            self.e.save_cfg(my_exits={k: [k == name, val] for k in ("stop", "take", "trail", "timed")})
            self.e.buy("15m", "up", 1.5)
            self.to(self.m.t + 2)
            self.assertEqual(self.trade()["status"], "open")
            self.m.bids = [(bid, 500)]
            self.m.asks = [(bid + .01, 500)]
            self.to(self.m.t + 2)
            self.assertEqual(self.trade()["status"], "closed", name)

    def test_limit_waits_for_its_price(self):
        self.to(T0 + 5)
        self.e.place_limit("5m", "up", 0.60, 2)
        self.to(T0 + 10)
        self.assertEqual(self.e.db.q("SELECT * FROM trades"), [])
        self.m.asks = [(0.59, 500)]; self.m.bids = [(0.58, 500)]
        self.to(T0 + 12)
        self.assertAlmostEqual(self.trade()["entry"], 0.59)


class Maths(unittest.TestCase):
    def test_twap(self):
        h = [(0, 10.0), (10, 20.0), (20, 30.0)]
        self.assertAlmostEqual(M.twap(h, 0, 20), 15)
        self.assertIsNone(M.twap(h, -60, 0))                       # joined late
        self.assertIsNone(M.twap([(0, 1.0), (50, 2.0)], 0, 60))    # hole in the data

    def test_fair_matches_simulation(self):
        import random
        r = random.Random(1)
        for left in (120, 30):
            wins, n = 0, 4000
            for _ in range(n):
                p, tot = 47040.0, 47040.0 * max(0, 60 - left)
                for s in range(left):
                    p += r.gauss(0, 5)
                    if left - s <= 60: tot += p
                wins += tot / 60 >= 47000
            self.assertAlmostEqual(M.fair_up(47040.0, 47000.0, left, 5.0, 47040.0)[0], wins / n, delta=0.035)

    def test_learning_moves_toward_what_happened(self):
        x = dict.fromkeys(M.FEATURES, 1.0)
        w = M.learn(M.PRIOR, x, False, 0)
        self.assertLess(M.predict(w, x), M.predict(M.PRIOR, x))

    def test_eastern_time(self):
        self.assertEqual(clock.et(1798797600).strftime("%Y-%m-%d %H:%M"), "2027-01-01 05:00")
        self.assertEqual(clock.et(1782907200).strftime("%H:%M"), "08:00")   # July, daylight time

    def test_ninety_percent_wins_can_still_fail(self):
        d = tempfile.TemporaryDirectory()
        db = Store(Path(d.name) / "x.db")
        for i in range(200):
            db.insert("trades", source="bot", status="closed", ts_close=i, cost=.9, fee_in=.01, fee_out=0, entry=.9,
                      pnl=-.91 if i % 10 == 0 else .09)
        r = stats.readiness(db, 100)
        ok = {n: k for n, k, _ in r["items"]}
        self.assertTrue(ok["Win rate is 80% or better"])
        self.assertFalse(ok["Profitable after fees"])
        self.assertFalse(r["ready"])
        db.c.close(); d.cleanup()


class Guide(Base):
    def rows(self, step, n=60, v=1.0):
        t0 = T0 - n * 60
        return [[t0 + i * 60, 100 + step * i, 101 + step * i, 99 + step * i, 100 + step * (i + 1), v] for i in range(n)]

    def test_lessons_follow_the_trend_and_need_history(self):
        up, down = (M.lessons(self.rows(1), s, T0) for s in ("up", "down"))
        for k in ("15-minute trend", "9 EMA vs 21 EMA", "VWAP side"):
            self.assertIs(up[k], True, k)
            self.assertIs(down[k], False, k)
        self.assertEqual(M.lessons(self.rows(1)[:20], "up", T0), {})
        self.assertEqual(M.lessons(self.rows(1), "up", T0 + 900), {})       # old candles say nothing

    def test_fakeout_warns_only_the_breakout_side(self):
        c = self.rows(0)
        c[-3][2] = 110                                                    # spiked above the range, came back
        self.assertIs(M.lessons(c, "up", T0)["No fakeout"], False)
        self.assertIs(M.lessons(c, "down", T0)["No fakeout"], True)
        self.assertIsNone(M.lessons(self.rows(0), "up", T0)["No fakeout"])

    def test_exit_experiment_sells_at_the_buyers_price(self):
        s = {"side": "up", "ask": 0.81, "exit": None}
        r = {"snap": s, "book": feeds.make_book([(0.80, 9)], [(0.81, 9)], self.m.t), "market": {"slug": "x", "fee": None}}
        self.e.test_exit(r, 60)
        self.assertIsNone(s["exit"])
        r["book"] = feeds.make_book([(0.74, 9)], [(0.75, 9)], self.m.t)
        self.e.test_exit(r, 60)
        self.assertAlmostEqual(s["exit"], 0.74 - 0.11 * 0.74 * 0.26)


class AutoExit(Base):
    def at(self, bid):
        self.m.bids, self.m.asks = [(bid, 500)], [(round(bid + .01, 2), 500)]
        self.to(self.m.t + 1)
        return self.trade() if self.e.db.val("SELECT COUNT(*) FROM trades") else None

    def test_stop_and_target_only_ever_go_up(self):
        import random
        self.to(T0 + 5)
        self.at(.60)
        self.e.buy("15m", "up", 3)
        t = self.trade()
        self.assertAlmostEqual(t["stop_px"], t["entry"] - .10)
        rnd, last, bid = random.Random(4), t, .60
        for i in range(200):
            bid = min(.95, max(last["stop_px"] + .011, round(bid + rnd.choice((-.02, -.01, .01, .02)), 2)))
            if bid >= last["take_px"]: break
            if i == 50: self.e.save_cfg(auto_exit={"on": True, "trail": 40, "take": 2, "lead": 0})   # looser settings must not loosen it
            t = self.at(round(bid, 2))
            if t["status"] != "open": break
            self.assertGreaterEqual(t["stop_px"], last["stop_px"])
            self.assertGreaterEqual(t["take_px"], last["take_px"])
            last = t
        self.assertGreater(i, 20)

    def test_stop_follows_then_sells(self):
        self.to(T0 + 5)
        self.at(.60)
        self.e.cfg["auto_exit"]["take"] = 38
        self.e.buy("15m", "up", 3)
        self.assertAlmostEqual(self.at(.80)["stop_px"], .70)
        self.assertEqual(self.at(.71)["status"], "open")
        t = self.at(.70)
        self.assertEqual((t["status"], t["reason"]), ("closed", "trailing stop at 70c"))
        self.assertGreater(t["pnl"], 0)

    def test_target_rises_with_the_win_chance_and_survives_a_restart(self):
        self.to(T0 + 5)
        self.at(.60)
        self.e.buy("15m", "up", 3)
        t = self.trade()
        for p, want in ((.90, .93), (.50, .93), (.999, .99)):
            self.e.ratchet(self.trade(), t["best"], {"p": p, "age": 0})
            self.assertAlmostEqual(self.trade()["take_px"], want)
        e2 = self.make()
        e2.ratchet(self.trade(), .1, {"p": .1, "age": 0})
        self.assertAlmostEqual(self.trade()["take_px"], .99)
        e2.pool.shutdown(); e2.db.c.close()


class LosingStreak(Base):
    def lose(self, n, pnl=-1.0, source="bot"):
        for _ in range(n):
            self.m.t += 1
            i = self.e.db.insert("trades", source=source, tf="5m", slug="x", start=T0, side="up", qty=2, entry=.9, cost=1, fee_in=0, ts_open=self.m.t,
                                 day_open="x", rem=0, best=.9, status="open", market="{}", stop_px=.7, proceeds=0)
            self.e.db.update("trades", "id", i, proceeds=1 + pnl)
            self.e._close(self.e.db.one("SELECT * FROM trades WHERE id=?", i), .7, "trailing stop at 70c", self.m.t)

    def test_breaks_after_more_than_six_and_comes_back(self):
        self.e.set_mode("practice")
        self.lose(6)
        self.assertEqual((self.e.losing_streak(), self.e.on_break(self.m.t)), (6, 0))
        self.assertEqual(self.e.room("bot", self.m.t)[1], "")
        self.lose(1)
        at = self.m.t
        self.assertIn("Taking a break after 7 losses", self.e.room("bot", at)[1])
        self.assertGreater(self.e.room("you", at)[0], 0)                     # your own trades aren't blocked
        e2 = self.make()                                                      # a restart doesn't end the break
        self.assertIn("Taking a break", e2.room("bot", at + 60)[1])
        e2.pool.shutdown(); e2.db.c.close()
        self.assertNotIn("break", self.e.room("bot", at + 7201)[1])
        self.assertEqual(self.e.losing_streak(), 0)                           # and the count starts again
        self.assertEqual(len(self.e.db.q("SELECT * FROM events WHERE msg LIKE '7 losses in a row%'")), 1)

    def test_a_win_resets_it_and_manual_losses_dont_count(self):
        self.e.set_mode("practice")
        self.lose(6); self.lose(1, pnl=.5); self.lose(6); self.lose(3, source="you")
        self.assertEqual((self.e.losing_streak(), self.e.on_break(self.m.t)), (6, 0))

    def test_rounds_are_still_scored_during_a_break(self):
        self.to(T0)
        self.e.save_cfg(bot_on=True)
        self.e.db.put("break", {"at": T0 - 10, "until": T0 + 7200, "losses": 7})
        self.m.bids, self.m.asks = [(0.79, 500)], [(0.80, 500)]
        self.m.result = "up"
        self.to(T0 + 306, drift=0.6)
        self.assertEqual(self.e.db.q("SELECT * FROM trades"), [])
        self.assertGreater(self.e.n, 0)


class Moon(Base):
    def test_phases_and_hours(self):
        at = lambda s: datetime.fromisoformat(s).timestamp()
        # Real dates of the four main phases in 2026-27
        for day, name in (("2026-12-09", "New moon"), ("2026-12-17", "First quarter"), ("2026-12-24", "Full moon"), ("2026-12-30", "Last quarter")):
            self.assertEqual(moon.moon(at(day + "T12:00+00:00"))[0], name)
        self.assertEqual(moon.moon(at("2026-12-24T15:00+00:00")), ("Full moon", "up"))            # 10 AM Eastern
        self.assertEqual(moon.moon(at("2026-12-24T14:00+00:00"))[1], None)                         # before the open
        self.assertEqual(moon.moon(at("2026-12-24T21:00+00:00"))[1], None)                         # 4 PM: closed
        self.assertEqual(moon.moon(at("2026-12-09T19:30+00:00"))[1], None)                         # new moon: last hour only
        self.assertEqual(moon.moon(at("2026-12-09T20:30+00:00"))[1], "up")
        self.assertEqual(moon.moon(at("2026-12-26T16:00+00:00"))[1], None)                         # Saturday

    def test_filter_is_off_until_switched_on(self):
        self.to(T0 + 200, drift=0.6)
        names = lambda: {g[0]: g[1] for g in self.e.r["5m"]["gates"]}
        self.assertNotIn("Moon doesn't disagree", names())
        self.e.save_cfg(moon_filter=True)
        with mock.patch("bot.engine.moon", return_value=("Full moon", "down")):
            self.to(T0 + 201, drift=0.6)
            self.assertIs(names()["Moon doesn't disagree"], False)

    def test_replay_takes_both_sides(self):
        from tools import replay
        for up in (True, False):
            k = 1 if up else -1
            # Coinbase order: low, high, open, close. Bitcoin moves steadily one way.
            C = {T0 - 1800 + 60 * i: [47000 + k * 9 * i - 12, 47000 + k * 9 * i + 12, 47000 + k * 9 * (i - 1), 47000 + k * 9 * i] for i in range(40)}
            px = [(T0 + 60 * i, .92 if up else .09, .09 if up else .92) for i in range(1, 5)]
            (r, pts), = replay.prepare({"R": [{"tf": "5m", "s": T0, "up": up, "px": px}], "C": C})
            t = replay.trade(r, pts, replay.NEW)
            self.assertEqual(t[1], "up" if up else "down")
            self.assertGreater(t[2], 0)


class RealTime(unittest.TestCase):
    def tearDown(self):
        feeds._sync = None
        feeds.skew.clear()

    def test_wrong_computer_clock_is_ignored(self):
        real = time.time()
        for off in (-16, 16, 3600):
            with mock.patch.object(feeds, "get_json", return_value={"epoch": real}), mock.patch.object(feeds.time, "time", return_value=real + off):
                feeds.sync_clock()
                self.assertAlmostEqual(feeds.now(), real, delta=0.5)
                self.assertAlmostEqual(feeds.pc_clock_off(), off, delta=0.5)

    def test_failed_check_keeps_the_last_good_time(self):
        with mock.patch.object(feeds, "get_json", return_value={"epoch": 1000.0}):
            feeds.sync_clock()
        with mock.patch.object(feeds, "get_json", side_effect=RuntimeError("offline")), self.assertRaises(RuntimeError):
            feeds.sync_clock()
        self.assertAlmostEqual(feeds.now(), 1000, delta=0.5)


class Practice(Base):
    def test_several_trades_at_once_within_practice_limits(self):
        self.e.set_mode("practice")
        self.to(T0 + 5)
        for tf in ("5m", "15m", "1h"):
            self.e.buy(tf, "up", 50, "bot")
        ts = self.e.db.q("SELECT * FROM trades WHERE status='open'")
        self.assertEqual(len(ts), 3)
        self.assertTrue(all(abs(t["cost"] + t["fee_in"] - 5) < 1e-6 for t in ts))
        self.assertAlmostEqual(self.e.room("bot", self.m.t)[0], 5)
        self.assertEqual(self.e.guard["max_daily_loss_usd"], 5.0)            # the real limits are untouched
        self.e.set_mode("strict")
        self.assertEqual(self.e.room("bot", self.m.t)[0], 0)

    def test_old_practice_numbers_move_up_but_own_choices_stay(self):
        def restart(prob, trail, mode="practice"):
            self.e.save_cfg(mode=mode, min_prob=prob, auto_exit={"on": True, "trail": trail, "take": 12, "lead": 3}, preset=1)
            e = self.make()
            got = e.cfg["min_prob"], e.cfg["auto_exit"]["trail"]
            e.pool.shutdown(); e.db.c.close()
            return got
        self.assertEqual(restart(.65, 10), (.90, 20))
        self.assertEqual(restart(.70, 15), (.70, 15))
        self.assertEqual(restart(.80, 10, "strict"), (.80, 10))

    def test_edge_moves_up_and_learned_model_must_beat_the_market(self):
        self.e.save_cfg(mode="practice", min_prob=.9, min_edge=0.0, auto_exit={"on": True, "trail": 10, "take": 12, "lead": 3}, preset=2)
        e = self.make()
        self.assertEqual((e.cfg["min_edge"], e.cfg["auto_exit"]["trail"]), (.04, 10))         # 10c was the owner's own choice by then
        e.pool.shutdown(); e.db.c.close()
        for market, want in ((.9, False), (.7, True)):                                        # the learned model said 80%, and it went up
            self.e.db.c.execute("DELETE FROM rounds")
            for i in range(120):
                self.e.db.insert("rounds", slug=f"{market}-{i}", tf="5m", start=i, outcome="up", snap=json.dumps({"p_learn": .8, "p_start": .6, "p_market": market}))
            self.e.review()
            self.assertIs(self.e.promoted, want)
        self.assertEqual((e.w["fair"], e.w["market"]), (.40, .73))                            # head start from the blind test
        rows = [[.20, .21, .21]] * 50 + [[.22, .2105, .2105]] * 50                            # a lead this noisy could be luck
        self.assertFalse(M.clearly_better([[a - .001, b, c] for a, b, c in rows]))

    def test_trades_remember_their_rules(self):
        self.e.set_mode("practice")
        self.e.cfg["auto_exit"]["trail"] = 20
        self.to(T0 + 5)
        self.e.buy("15m", "up", 3, "bot")
        self.assertEqual(self.trade()["rules"], "Practice: 90%+, 4c edge, 20c stop")
        self.e.sell(1, "trailing stop at 60c")
        d = stats.learning(self.e.db, self.e)
        self.assertEqual((d["by_rules"][0]["name"], d["by_exit"][0]["name"]), ("Practice: 90%+, 4c edge, 20c stop", "trailing stop"))

    def test_line_survives_a_restart(self):
        self.to(T0 + 5)
        e2 = self.make()
        e2.fetch(self.m.t)
        self.assertAlmostEqual(e2.r["1h"]["own"], self.e.r["1h"]["own"])
        e2.pool.shutdown(); e2.db.c.close()


class Updater(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)
        for f, v in (("bot/server.py", "old"), ("bot/gone.py", "old"), ("web/index.html", "old"), ("config/guardrails.json", "mine"), ("data/paper.db", "trades"), ("start.bat", "old")):
            (self.root / f).parent.mkdir(exist_ok=True)
            (self.root / f).write_text(v)

    def tearDown(self):
        self.dir.cleanup()

    def zip(self, **extra):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            for f, v in {"bot/server.py": "x = 1", "web/index.html": "new", "config/guardrails.json": "theirs", "start.bat": "new", "launch.py": "x = 2", **extra}.items():
                z.writestr("bot-main/" + f, v)
        return b.getvalue()

    def read(self, f):
        return (self.root / f).read_text()

    def test_update_keeps_trades_and_limits_and_can_be_undone(self):
        undo = launch.install(self.zip(), self.root)
        self.assertEqual((self.read("bot/server.py"), self.read("web/index.html"), self.read("launch.py")), ("x = 1", "new", "x = 2"))
        self.assertEqual((self.read("config/guardrails.json"), self.read("data/paper.db"), self.read("start.bat")), ("mine", "trades", "old"))
        self.assertFalse((self.root / "bot/gone.py").exists())
        undo()
        self.assertEqual((self.read("bot/server.py"), self.read("bot/gone.py"), self.read("web/index.html")), ("old", "old", "old"))

    def test_bad_downloads_change_nothing(self):
        for bad in (b"not a zip", self.zip(**{"bot/server.py": "def broken(:"}), self.zip(**{"../../evil.py": "x"})):
            with self.assertRaises(launch.BadUpdate):
                launch.install(bad, self.root)
            self.assertEqual(self.read("bot/server.py"), "old")
        self.assertFalse((self.root.parent / "evil.py").exists())


KEY = {"key_id": "1a2b3c4d-1234-1234-1234-1a2b3c4d5e6f", "secret": "nWGxne/9WmC6hEr0kuwsxERJxWl7MmkZcDusAxyuf2A="}


class AccountLink(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.old = account.KEY_FILE, account._open
        account.KEY_FILE = Path(self.dir.name) / "k" / "key.json"

    def tearDown(self):
        account.KEY_FILE, account._open = self.old
        self.dir.cleanup()

    def test_signature_matches_the_standard(self):                  # RFC 8032, tests 1 and 3
        s = account.sign(bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60"), b"")
        self.assertEqual(s.hex(), "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b")
        s = account.sign(bytes.fromhex("c5aa8df43f9f837bedb7442f31dcb7b166d38535076f094b85ce3a2e0b4458f7"), bytes.fromhex("af82"))
        self.assertEqual(s.hex(), "6291d657deec24024827e69c3abe01a30ce548a284743a445e3680d7db5ac3ac18ff9b538d16f290ae67f760984dc6594a7c15e9716ed28dc027beceea1ec40a")

    def test_only_reads(self):
        seen = []

        def fake(req, timeout):
            seen.append((req.get_method(), req.full_url))
            return io.BytesIO(json.dumps({"balances": [{"currency": "USD", "currentBalance": 12.5, "buyingPower": 10}]} if "balances" in req.full_url else
                                         {"positions": {"a": {"netPosition": "3", "cost": {"value": "1.20"}}, "b": {"netPosition": "0"}}}).encode())
        account._open = fake
        account.save(KEY)
        a = account.Account()
        a.refresh()
        self.assertEqual((a.state["state"], a.state["cash"], len(a.state["positions"]), a.state["positions"][0]["cost"]), ("ok", 12.5, 1, 1.2))
        self.assertEqual(seen, [("GET", "https://api.polymarket.us/v1/account/balances"), ("GET", "https://api.polymarket.us/v1/portfolio/positions")])
        self.assertNotIn(KEY["secret"], json.dumps(a.state))

    def test_problems_are_explained_without_leaking_the_key(self):
        for bad in (("nope", KEY["secret"]), (KEY["key_id"], "abc"), (KEY["key_id"], KEY["secret"][:-5])):
            with self.assertRaises(account.AccountError) as x:
                account.clean(*bad)
            self.assertNotIn(bad[1], str(x.exception))
        self.assertEqual(account.clean(f" {KEY['key_id']}\n", "\x16" + KEY["secret"] + "\r"), (KEY["key_id"], KEY["secret"]))
        a = account.Account()
        a.refresh()
        self.assertEqual(a.state, {"state": "none"})
        account.KEY_FILE.parent.mkdir()
        account.KEY_FILE.write_text("{broken")
        a.refresh()
        self.assertEqual(a.state["state"], "error")

    def test_full_key_with_a_typo_is_caught(self):
        import base64
        seed = base64.b64decode(KEY["secret"])
        full = seed + bytes.fromhex("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")       # RFC 8032 test 1
        account.clean(KEY["key_id"], base64.b64encode(full).decode())
        for i in (0, 20, 40, 63):
            bad = bytearray(full)
            bad[i] ^= 1
            with self.assertRaisesRegex(account.AccountError, "wrong character"):
                account.clean(KEY["key_id"], base64.b64encode(bytes(bad)).decode())

    def test_secret_comes_from_the_clipboard_and_is_asked_again_until_whole(self):
        import contextlib
        copied = iter(["", KEY["key_id"], KEY["secret"][:20], KEY["secret"][:22] + "\r\n" + KEY["secret"][22:] + "\r\n"])
        out = io.StringIO()
        with mock.patch.object(account.getpass, "getpass", return_value=""), mock.patch.object(account, "clipboard", lambda: next(copied)), contextlib.redirect_stdout(out):
            self.assertEqual(account.ask_secret(KEY["key_id"]), KEY["secret"])
        for said in ("Nothing is copied", "The Key ID is what's copied", "it has 20 characters"):
            self.assertIn(said, out.getvalue())
        self.assertNotIn(KEY["secret"][:20], out.getvalue())
        with mock.patch.object(account.getpass, "getpass", return_value=KEY["secret"]), mock.patch.object(account, "clipboard", lambda: ""), contextlib.redirect_stdout(out):
            self.assertEqual(account.ask_secret(KEY["key_id"]), KEY["secret"])            # pasting still works

    @unittest.skipUnless(sys.platform == "win32" and os.environ.get("CI"), "changes the clipboard, so only on GitHub's Windows machine")
    def test_reads_the_real_windows_clipboard(self):
        import subprocess
        subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value $env:COPIED"], check=True, env={**os.environ, "COPIED": KEY["secret"]})
        self.assertEqual(account.clipboard(), KEY["secret"])

    def test_waits_for_a_new_key_then_explains(self):
        import contextlib
        import urllib.error
        calls, said = [], b"API key not found\n"

        def fake(req, timeout):
            calls.append(1)
            if len(calls) < 3 or said != b"API key not found\n":
                raise urllib.error.HTTPError(req.full_url, 401, "", {}, io.BytesIO(said))
            return io.BytesIO(b"{}")
        account._open = fake
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertIsNone(account.connect(KEY, wait=0)["cash"])
            calls.clear()
            with self.assertRaisesRegex(account.NotActive, "doesn't recognise"):
                account.connect(KEY, tries=2, wait=0)
        calls.clear()                                # refused for now: kept, and picked up once it is accepted
        with mock.patch.object(account, "ask_key_id", lambda: KEY["key_id"]), mock.patch.object(account, "ask_secret", lambda k: KEY["secret"]), \
                mock.patch.object(account, "connect", side_effect=account.NotActive("x")), mock.patch.object(account.feeds, "sync_clock"), \
                mock.patch.object(sys, "argv", ["account"]), contextlib.redirect_stdout(io.StringIO()) as out:
            account.main()
        self.assertNotIn(KEY["secret"], out.getvalue())
        a = account.Account()
        a.refresh()
        self.assertEqual(a.state["state"], "error")
        calls.extend([1, 1])
        a.refresh()
        self.assertEqual(a.state["state"], "ok")
        said = b"API key timestamp expired\n"
        with self.assertRaisesRegex(account.AccountError, "time on the request"):
            account.connect(KEY, wait=0)


if __name__ == "__main__":
    unittest.main()
