"""The trading loop: read the market, decide, paper-fill, exit, settle, learn."""
import json
import math
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from . import feeds, model as M, stats
from .clock import et, et_day, session
from .moon import moon

LEN = {"5m": 300, "15m": 900, "1h": 3600}       # the rounds Polymarket US offers
CHECK = {"5m": 90, "15m": 180, "1h": 600}        # seconds left when every round is scored for learning
# Strict is the guide's checklist with the handoff's limits. Practice has looser limits, so that a
# paper account makes enough trades to learn from. Result per $1 spent on real rounds, November and then
# December 2026: 65% win chance and a 10c stop -3.6%, -4.4%. 90% and 20c -1.2%, -1.1%. Adding a 4c edge
# +2.1%, +0.5% (about 200 trades a month, give or take 4-5%). The 4c was picked from November alone, so
# December is the fair test: promising, not proven. Repeat with tools/replay.py and tools/blind.py
STRICT = {"min_prob": 0.80, "min_edge": 0.05, "min_z": 1.0, "max_spread": 0.02, "max_crosses": 4,
          "win_5m": [60, 120], "win_15m": [60, 300], "win_1h": [120, 1200]}
PRACTICE = {"min_prob": 0.90, "min_edge": 0.04, "min_z": 0.4, "max_spread": 0.03, "max_crosses": 12,
            "win_5m": [30, 210], "win_15m": [60, 660], "win_1h": [120, 2700]}
PRACTICE_LIMITS = {"max_notional_usd": 5.0, "max_daily_loss_usd": 25.0, "max_orders_per_day": 100, "cooldown_minutes": 0}
DEFAULTS = {
    "bot_on": True, "killed": False, "dry_run": False, "mode": "practice", **PRACTICE,
    # Every trade: sell if the price falls `trail` cents from its best; first target `take` cents above
    # the entry, then `lead` cents above the bot's win chance whenever that is higher.
    "auto_exit": {"on": True, "trail": 20, "take": 12, "lead": 3}, "preset": 3, "moon_filter": False,
    # After this many bot losses in a row, stop trading for a while. Rounds are still scored and learned from.
    "streak": {"on": True, "losses": 7, "hours": 2},
    "bot_exits": {"stop": [False, 30], "take": [False, 95], "trail": [False, 10], "timed": [False, 20]},
    "my_exits": {"stop": [False, 30], "take": [False, 95], "trail": [False, 10], "timed": [False, 20]},
}
MIN_LEARN = 100
FEE = 0.11          # Polymarket US taker fee coefficient for BTC rounds (January 2027)
MAX_AGE = 5         # seconds: never act on prices older than this


class Refused(Exception):
    """An order the guardrails or the market would not allow."""


class Blocked(Refused):
    """Refused by a guardrail, as opposed to by the market."""


class Engine:
    def __init__(self, store, price, venue, guard, clock=feeds.now, tick=1.0, logs=None):
        self.logs = Path(logs) if logs else None     # JSON files other tools can read
        if self.logs:
            self.logs.mkdir(parents=True, exist_ok=True)
        if guard.get("allow_live"):
            raise SystemExit("allow_live is true, but this build is paper-only and has no live trading. Set it to false.")
        self.db, self.price, self.venue, self.guard = store, price, venue, guard
        self.now, self.tick_s, self.sync_due = clock, tick, 0
        self.lock = threading.RLock()
        self.pool = ThreadPoolExecutor(12)
        self.hist, self.tape = deque(maxlen=60000), deque(maxlen=5000)
        self.last_id, self.price_ok, self.candles, self.candles_ts = 0, 0, [], 0
        self.r, self.errors, self.retry = {}, {}, {}
        self.basis = 0.0            # settlement index minus Coinbase, in dollars
        saved, self.upgraded = store.get("settings", {}), False
        self.cfg = {**json.loads(json.dumps(DEFAULTS)), **saved}
        if saved and "mode" not in saved:                # settings from before practice mode existed
            self.cfg.update(PRACTICE)
        elif saved and saved.get("preset", 1) < DEFAULTS["preset"] and self.cfg["mode"] == "practice":
            # Move earlier practice numbers to the new ones. Anything changed by hand stays.
            if self.cfg["min_prob"] == 0.65:
                self.cfg["min_prob"] = PRACTICE["min_prob"]
            if self.cfg["min_edge"] == 0.0:
                self.cfg["min_edge"] = PRACTICE["min_edge"]
            if saved.get("preset", 1) < 2 and self.cfg["auto_exit"]["trail"] == 10:
                self.cfg["auto_exit"]["trail"] = DEFAULTS["auto_exit"]["trail"]
            self.upgraded = True
        self.cfg["preset"] = DEFAULTS["preset"]
        self.w = store.get("weights") or dict(M.SEED)
        if saved and saved.get("preset", 1) < 3:          # head start from the blind test; the other signals stay as learned here
            self.w.update({k: M.SEED[k] for k in ("fair", "market")})
            store.put("weights", self.w)
        self.n = store.get("learned", 0)
        self.promoted = store.get("promoted", False)
        self.stop = False
        self.log("system", f"Started in paper mode on {venue.name} prices. No real orders are possible.")
        if self.upgraded:
            self.save_cfg()
            self.log("system", f"Practice rules updated. Now: {self.rules()}. Any numbers you changed yourself were kept.")
        if self.promoted:
            self.review()

    def log(self, kind, msg, tf=None):
        self.db.insert("events", ts=self.now(), kind=kind, tf=tf, msg=msg)

    # ---------------------------------------------------------------- log files
    def _append(self, name, row):
        if self.logs:
            with open(self.logs / name, "a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")

    def _write(self, name, data):
        if self.logs:
            tmp = self.logs / (name + ".tmp")
            tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
            tmp.replace(self.logs / name)

    def guard_state(self):
        now = self.now()
        last = self.db.q("SELECT tf, MAX(ts_open) AS t FROM trades GROUP BY tf")
        iso = lambda t: datetime.fromtimestamp(t, timezone.utc).isoformat()
        return {"date": et_day(now), "last_order_by_symbol": {f"BTC-UPDOWN-{r['tf'].upper()}": iso(r["t"]) for r in last},
                "orders": self.db.val("SELECT COUNT(*) FROM trades WHERE source='bot' AND day_open=?", et_day(now))}

    def audit(self, status, tf, side, usd, source, reasons=(), **kw):
        row = {"ts": self.now(), "status": status, "dry_run": status == "DRY_RUN_APPROVED", "reasons": list(reasons),
               "order": {"symbol": f"BTC-UPDOWN-{tf.upper()}", "side": side, "notional_usd": round(usd, 2),
                         "strategy": "bot" if source == "bot" else "manual"}, **kw}
        self._append("paper_order_audit.jsonl", row)
        return row

    def daily_task(self, now):
        """11:55 PM Eastern: write the day's results to logs/daily_calendar.json."""
        t, day = et(now), et_day(now)
        if (t.hour, t.minute) < (23, 55) or self.db.get("calendar_day") == day:
            return
        rows = self.db.q("SELECT day, COUNT(*) AS trades, SUM(pnl>0) AS wins, SUM(pnl) AS pnl FROM trades WHERE status='closed' GROUP BY day")
        self._write("daily_calendar.json", {"updated": t.isoformat(timespec="seconds"), "days": rows})
        self.db.put("calendar_day", day)
        x = next((r for r in rows if r["day"] == day), {"trades": 0, "pnl": 0})
        self.log("calendar", f"Day saved: {x['trades']} trades, {x['pnl']:+.2f}")

    def save_cfg(self, **kw):
        with self.lock:
            self.cfg.update(kw)
            self.db.put("settings", self.cfg)

    def set_mode(self, mode):
        if mode not in ("practice", "strict"):
            raise Refused("Mode is practice or strict")
        self.save_cfg(mode=mode, **(PRACTICE if mode == "practice" else STRICT))

    def rules(self):
        """A short name for the rules in force, stored with each trade so results can be compared."""
        c = self.cfg
        return f"{c['mode'].title()}: {c['min_prob'] * 100:.0f}%+, {c['min_edge'] * 100:.0f}c edge, " + (f"{c['auto_exit']['trail']:.0f}c stop" if c["auto_exit"]["on"] else "no automatic stop") + (", Moon filter" if c["moon_filter"] else "")

    # ---------------------------------------------------------------- account
    def limits(self):
        """The limits in force. Only practice mode is looser than config/guardrails.json."""
        g = self.guard
        return {**g, **PRACTICE_LIMITS, **g.get("practice", {})} if self.cfg["mode"] == "practice" else g

    def cash(self):
        return self.guard["start_balance_usd"] + self.db.val(
            "SELECT SUM(proceeds-cost-fee_in-fee_out) FROM trades")

    def open_risk(self):
        return self.db.val("SELECT SUM(MAX(0,cost+fee_in+fee_out-proceeds)) FROM trades WHERE status='open'")

    def day_pnl(self, now):
        return self.db.val("SELECT SUM(pnl) FROM trades WHERE status='closed' AND day=?", et_day(now))

    def room(self, source, now):
        """(dollars that may be spent right now, why not). The daily loss limit counts open
        trades as if they will lose, so it holds even when a trade goes to zero."""
        g = self.limits()
        if self.cfg["killed"]:
            return 0, "Kill switch is on"
        if source == "bot":
            n = self.db.val("SELECT COUNT(*) FROM trades WHERE source='bot' AND day_open=?", et_day(now))
            if n >= g["max_orders_per_day"]:
                return 0, f"Daily order cap reached ({n}/{g['max_orders_per_day']})"
            until = self.on_break(now)
            if until:
                return 0, f"Taking a break after {self.db.get('break')['losses']} losses in a row, {math.ceil((until - now) / 60)} min left"
            last = self.db.val("SELECT MAX(ts_open) FROM trades WHERE source='bot'")
            wait = last + g["cooldown_minutes"] * 60 - now if last else 0
            if wait > 0:
                return 0, f"Cooldown: {math.ceil(wait / 60)} min left"
        left = g["max_daily_loss_usd"] + min(0, self.day_pnl(now)) - self.open_risk()
        if left < 1:
            return 0, ("Your open trade already uses today's loss limit" if self.open_risk() else "Daily loss limit: nothing left to risk today")
        return min(g["max_notional_usd"], left, self.cash()), ""

    def on_break(self, now):
        """When the current losing-streak break ends, or 0. Stored, so a restart can't skip it."""
        b = self.db.get("break")
        return b["until"] if b and self.cfg["streak"]["on"] and b["at"] <= now < b["until"] else 0

    def losing_streak(self):
        """Bot losses in a row since the last win or the last break."""
        n, since = 0, (self.db.get("break") or {}).get("at", 0)
        for t in self.db.q("SELECT pnl FROM trades WHERE source='bot' AND status='closed' AND ts_close>? ORDER BY ts_close DESC, id DESC LIMIT 100", since):
            if t["pnl"] > 0:
                break
            n += 1
        return n

    def maybe_break(self, now):
        c, n = self.cfg["streak"], self.losing_streak()
        if not c["on"] or n < c["losses"] or self.on_break(now):
            return
        self.db.put("break", {"at": now, "until": now + c["hours"] * 3600, "losses": n})
        self.review()
        why = stats.losses(self.db, n)
        self.log("system", f"{n} losses in a row: no new bot trades for {c['hours']:g} hours. Still watching and scoring every round. "
                           + "What went wrong: " + "; ".join(f"{x['name'].lower()} ({x['n']})" for x in why) + ".")

    # ---------------------------------------------------------------- data
    def _safe(self, key, fn, *a):
        try:
            v = fn(*a)
            if self.errors.pop(key, None):
                self.log("system", f"{key}: back to normal")
            return v
        except feeds.NotFound:                       # e.g. a book that hasn't opened yet: just wait
            return None
        except Exception as e:                       # a feed failure must never stop the loop
            if key not in self.errors:
                self.log("error", f"{key}: {e}")
            self.errors[key] = str(e)
            return None

    def fetch(self, now):
        jobs = {}
        gap = now - self.price_ok
        jobs["px"] = self.pool.submit(self._safe, "Bitcoin price", self.price.trades, 1000 if gap > 3 else 100)
        if now - self.candles_ts > 20:
            self.candles_ts = now
            jobs["cd"] = self.pool.submit(self._safe, "Candles", self.price.candles)
        if self.now is feeds.now and time.monotonic() >= self.sync_due:
            self.sync_due = time.monotonic() + (10 if self._skew() >= 3 else 60)
            jobs["clock"] = self.pool.submit(self._safe, "Time check", feeds.sync_clock)
        for tf, ln in LEN.items():
            start = int(now // ln * ln)
            r = self.r.get(tf)
            if not r or r["start"] != start:
                with self.lock:
                    r = self.r[tf] = {"start": start, "market": None, "book": None, "line": None, "call": None,
                                      "own": None, "look": 0, "kept": False, "snap": None, "a": None, "gates": [], "saved": False, "done": False}
                    k = self.db.get("line_" + tf)        # measured before a restart, so still good
                    if k and k[0] == start:
                        r["own"], r["line"], r["kept"] = k[1], k[2], True
            # The official line is published a moment after the round opens, so keep asking.
            if now >= r["look"] and (not r["market"] or (self.venue.official_line and r["line"] is None)):
                r["look"] = now + 3
                jobs["m" + tf] = self.pool.submit(self._safe, f"{tf} market", self.venue.market, tf, start)
            if r["market"]:
                jobs["b" + tf] = self.pool.submit(self._safe, f"{tf} order book", self.venue.book, r["market"])
        out = {k: f.result() for k, f in jobs.items()}
        with self.lock:
            self._take_prices(out.get("px"), self.now())
            if out.get("cd"):
                self.candles = out["cd"]
            for tf in LEN:
                if out.get("m" + tf):
                    self.r[tf]["market"] = out["m" + tf]
                if out.get("b" + tf):
                    self.r[tf]["book"] = out["b" + tf]

    def _take_prices(self, tr, now):
        if tr is None:
            return
        for t in tr:
            if t[0] > self.last_id:
                self.last_id = t[0]
                self.hist.append((max(t[1], self.hist[-1][0]) if self.hist else t[1], t[2]))
                self.tape.append(t)
        self.price_ok = now
        # A quiet market is not a data gap: mark the price as still current.
        if self.hist and 1 < now - self.hist[-1][0] < 20:
            self.hist.append((now, self.hist[-1][1]))

    # ---------------------------------------------------------------- analysis
    def analyse(self, tf, now, hist):
        r, ln = self.r[tf], LEN[tf]
        start, end = r["start"], r["start"] + ln
        left = end - now
        if not hist:
            return
        spot = hist[-1][1]
        # "own" is the line measured on our own price feed. Comparing like with like cancels
        # the small constant gap between Coinbase and the index the market settles on.
        if r["own"] is None and now > start:
            r["own"] = M.twap(hist, start - 60, start)
        if r["line"] is None:
            r["line"] = r["market"].get("line") if self.venue.official_line and r["market"] else r["own"]
            if r["line"] and r["own"]:
                self.basis = r["line"] - r["own"]
        if r["line"] and not r["kept"]:
            r["kept"] = True
            self.db.put("line_" + tf, [start, r["own"], r["line"]])
        sig = M.sigma_per_sec(hist, now)
        a = {"left": left, "spot": spot, "line": r["line"], "sigma": sig, "age": now - self.price_ok,
             "book_age": now - r["book"]["ts"] if r["book"] else None}
        r["a"] = a
        for k in (30, 60):
            p = M.price_at(hist, now - k)
            a[f"mom{k}"] = spot - p if p else None
        fl = [t for t in self.tape if t[1] > now - 30]
        tot = sum(t[3] for t in fl)
        a["flow"] = sum(t[3] * t[4] for t in fl) / tot if tot else 0
        b = r["book"]
        if b:
            u, d = b["up"], b["down"]
            a.update(up=u["asks"][0][0] if u["asks"] else None, down=d["asks"][0][0] if d["asks"] else None,
                     up_bid=u["bids"][0][0] if u["bids"] else None, down_bid=d["bids"][0][0] if d["bids"] else None)
            a["spread"] = a["up"] - a["up_bid"] if a["up"] and a["up_bid"] else None
            for n in (1, 5):
                x, y = sum(q for _, q in u["bids"][:n]), sum(q for _, q in u["asks"][:n])
                a[f"imb{n}"] = (x - y) / (x + y) if x + y else 0
        if r["line"] is None or sig is None:
            return
        line = r["own"] or r["line"] - self.basis
        a["own"] = line
        so_far = M.twap(hist, end - 60, now) if left < 59 else None
        a["fair"], a["z"], a["sd"] = M.fair_up(spot, line, left, sig, so_far)
        a["exp"] = sig * math.sqrt(max(left, 0))
        side, cross = 0, 0
        for t, p in hist:
            if t >= start and abs(p - line) >= 2:
                s = 1 if p > line else -1
                cross += side not in (0, s)
                side = s
        a["cross"] = cross
        if r["call"] is None and 15 <= now - start <= 60:
            r["call"] = {"side": "up" if a["fair"] >= 0.5 else "down", "p": max(a["fair"], 1 - a["fair"])}
        if b and a["spread"] is not None and a["mom30"] is not None and a["mom60"] is not None:
            x = {"fair": M.logit(a["fair"]), "market": M.logit((a["up"] + a["up_bid"]) / 2),
                 "momentum": M.clamp((a["mom30"] + a["mom60"]) / 2 / (sig * 6.7), -3, 3),
                 "flow": a["flow"], "book": a["imb5"]}
            a["x"] = x
            a["p_start"], a["p_learn"] = M.predict(M.PRIOR, x), M.predict(self.w, x)
            a["p"] = a["p_learn"] if self.promoted else a["p_start"]
            rate = self.fee_rate(r["market"])
            for s, p in (("up", a["p"]), ("down", 1 - a["p"])):
                if a[s]:
                    a["edge_" + s] = p - a[s] - M.fee_per_share(a[s], rate)
        if r["market"] and not r["saved"] and r["call"]:
            r["saved"] = True
            self.db.c.execute("INSERT OR IGNORE INTO rounds(slug,tf,start,market,line,start_call,session) VALUES(?,?,?,?,?,?,?)",
                              (r["market"]["slug"], tf, start, json.dumps(r["market"]), r["line"], r["call"]["side"], session(start)))

    def fee_rate(self, m):
        # Always at least what your US account would pay, so results are not flattered.
        return max(FEE, float((m or {}).get("fee") or 0))

    @staticmethod
    def _skew():
        # Cached pages carry old dates, so believe the server that agrees with us best: a clock
        # that is really wrong disagrees with all of them.
        return min((abs(v) for v in list(feeds.skew.values())), default=0)

    def gates(self, tf, now):
        """The guide's pre-trade checklist. Every line must pass."""
        r, c = self.r[tf], self.cfg
        a = r["a"] or {}
        G = []
        add = lambda name, ok, txt: G.append([name, bool(ok), txt])
        skew = self._skew()
        fresh = a.get("age", 99) < MAX_AGE and (a["book_age"] if a.get("book_age") is not None else 99) < MAX_AGE and skew < 3
        add("Live data", fresh, f"clock is off by {skew:.0f}s, correcting" if skew >= 3 else "fresh" if fresh else "missing or old")
        add("Line known", a.get("line") is not None, f"${a['line']:,.0f}" if a.get("line") else "joined too late to measure it")
        if "p" not in a:
            one_sided = r["book"] and a.get("sigma") and a.get("spread") is None
            add("Model ready", False, "one side has no buyers or sellers" if one_sided else "still gathering prices")
            return None, G
        side = "up" if a["p"] >= 0.5 else "down"
        sg = 1 if side == "up" else -1
        p = a["p"] if sg > 0 else 1 - a["p"]
        lo, hi = c["win_" + tf]
        add("Entry window", lo <= a["left"] <= hi, f"{a['left']:.0f}s left, wants {lo}-{hi}s")
        add("Win chance", p >= c["min_prob"], f"{p:.0%}, needs {c['min_prob']:.0%}")
        e = a.get("edge_" + side)
        add("Edge after fees", e is not None and e >= c["min_edge"], f"{e * 100:+.1f}c, needs +{c['min_edge'] * 100:.0f}c" if e is not None else "no sellers")
        add("Distance (Z)", a["z"] * sg >= c["min_z"], f"{a['z']:+.2f}, needs {c['min_z']:.1f} toward {side}")
        add("Momentum agrees", a["mom30"] * sg > 0 and a["mom60"] * sg > 0, f"30s {a['mom30']:+.0f}, 60s {a['mom60']:+.0f}")
        add("Flow not against", a["flow"] * sg > -0.3, f"{a['flow']:+.2f}")
        add("Tight spread", a["spread"] <= c["max_spread"] + 1e-9, f"{a['spread'] * 100:.0f}c")
        if c["moon_filter"]:
            name, says = moon(now)
            add("Moon doesn't disagree", says in (None, side), f"{name}: " + (f"says {says}" if says else "no view right now"))
        add("Not choppy", a["cross"] <= c["max_crosses"], f"{a['cross']} line crosses")
        return side, G

    # ---------------------------------------------------------------- paper fills
    def _live_book(self, market):
        try:
            book = self.venue.book(market)
        except Exception as e:
            raise Refused(f"No live order book ({e})")
        age = self.now() - book["ts"]
        if age > MAX_AGE:
            raise Refused(f"Prices are {age:.0f}s old. Waiting for fresh ones, try again shortly")
        return book

    def buy(self, tf, side, usd, source="you", limit=None, why="", expect=None):
        with self.lock:
            now, r = self.now(), self.r.get(tf)
            if side not in ("up", "down") or not r or not r["market"]:
                raise Refused("That market isn't loaded yet")
            left = r["start"] + LEN[tf] - now
            if left < 5:
                raise Refused("Too close to the end of the round")
            room, reason = self.room(source, now)
            if reason:
                self.audit("BLOCKED_GUARDRAIL", tf, side, usd, source, [reason])
                self.log("blocked", f"{side.upper()} ${usd:.2f}: {reason}", tf)
                raise Blocked(reason)
            # Re-read the book: you get the price that is there now, not the one on screen.
            book = self._live_book(r["market"])
            r["book"] = book
            asks = book[side]["asks"]
            if not asks:
                raise Refused("Nobody is selling right now")
            seen = expect or asks[0][0]
            cap = limit if limit else seen + 0.02
            usd, rate = min(usd, room), self.fee_rate(r["market"])
            qty = cost = fee = 0.0
            for p, q in asks:
                if p > cap + 1e-9:
                    break
                f = M.fee_per_share(p, rate)
                take = min(q, (usd - cost - fee) / (p + f))
                if take <= 1e-6:
                    break
                qty, cost, fee = qty + take, cost + take * p, fee + take * f
            if cost < 1:
                raise Refused("Not enough for sale near that price")
            entry, a = cost / qty, r["a"] or {}
            p = a.get("p")
            who = "Bot" if source == "bot" else "You"
            if self.cfg["dry_run"]:
                self.log("dry", f"{who} would have bought {qty:.1f} {side.upper()} at {entry * 100:.1f}c (${cost:.2f} + ${fee:.2f} fee). {why}".strip(), tf)
                return self.audit("DRY_RUN_APPROVED", tf, side, cost + fee, source, entry=entry, qty=qty)
            tid = self.db.insert("trades", source=source, tf=tf, slug=r["market"]["slug"], start=r["start"], side=side,
                                 qty=qty, entry=entry, cost=cost, fee_in=fee, ts_open=now, day_open=et_day(now),
                                 stop_px=max(0.01, entry - self.cfg["auto_exit"]["trail"] / 100),
                                 take_px=min(0.99, entry + self.cfg["auto_exit"]["take"] / 100), slip=entry - seen, rem=qty, best=entry, status="open",
                                 prob=None if p is None else p if side == "up" else 1 - p, why=why, rules=self.rules(),
                                 market=json.dumps(r["market"]), session=session(now))
            self.log("buy", f"{who} bought {qty:.1f} {side.upper()} at {entry * 100:.1f}c "
                            f"(${cost:.2f} + ${fee:.2f} fee). {why}".strip(), tf)
            self._write("guardrail_state.json", self.guard_state())
            return self.audit("SUBMITTED_PAPER", tf, side, cost + fee, source, trade_id=tid, entry=entry, qty=qty)

    def sell(self, tid, reason, floor=0.0, frac=1.0):
        with self.lock:
            t = self.db.one("SELECT * FROM trades WHERE id=? AND status='open'", tid)
            if not t:
                raise Refused("That trade is already closed")
            now = self.now()
            if now >= t["start"] + LEN[t["tf"]]:
                raise Refused("The round is over. Waiting for the official result")
            bids = self._live_book(json.loads(t["market"]))[t["side"]]["bids"]
            want, got, fee, rate = t["rem"] * frac, 0.0, 0.0, self.fee_rate(json.loads(t["market"]))
            left = want
            for p, q in bids:
                if p < floor - 1e-9 or left <= 1e-9:
                    break
                x = min(q, left)
                got, fee, left = got + x * p, fee + x * M.fee_per_share(p, rate), left - x
            sold = want - left
            if sold <= 1e-9:
                raise Refused("No buyers at that price")
            kw = dict(rem=t["rem"] - sold, proceeds=t["proceeds"] + got, fee_out=t["fee_out"] + fee)
            self.db.update("trades", "id", tid, **kw)
            self.log("sell", f"Sold {sold:.1f} {t['side'].upper()} at {got / sold * 100:.1f}c ({reason})", t["tf"])
            if kw["rem"] <= 1e-6:
                self._close({**t, **kw}, kw["proceeds"] / t["qty"], reason, now)

    def _close(self, t, px, reason, now):
        pnl = t["proceeds"] - t["cost"] - t["fee_in"] - t["fee_out"]
        self.db.update("trades", "id", t["id"], status="closed", rem=0, exit_px=px, ts_close=now, day=et_day(now),
                       reason=reason, pnl=pnl)
        self._append("trade_outcomes.jsonl", {"event": "TRADE_CLOSED", "trade_id": t["id"], "ts": now, "symbol": f"BTC-UPDOWN-{t['tf'].upper()}",
                                              "side": t["side"], "source": t["source"], "cost": round(t["cost"] + t["fee_in"], 4),
                                              "realized_pnl": round(pnl, 4), "win": pnl > 0, "exit_reason": reason})
        self.log("win" if pnl > 0 else "loss", f"Trade #{t['id']} closed: {pnl:+.2f} ({reason})", t["tf"])
        if t["source"] == "bot" and pnl <= 0:
            self.maybe_break(now)

    def place_limit(self, tf, side, price, usd):
        with self.lock:
            r = self.r.get(tf)
            if side not in ("up", "down") or not 0.01 <= price <= 0.99 or not usd >= 1:
                raise Refused("Check the price (1-99c) and amount ($1 or more)")
            if not r or not r["market"]:
                raise Refused("That market isn't loaded yet")
            _, why = self.room("you", self.now())
            if why:
                self.audit("BLOCKED_GUARDRAIL", tf, side, usd, "you", [why])
                self.log("blocked", f"Limit {side.upper()} ${usd:.2f}: {why}", tf)
                raise Blocked(why)
            if self.cfg["dry_run"]:
                self.log("dry", f"You would have placed a limit: {side.upper()} at {price * 100:.0f}c for ${usd:.2f}", tf)
                return self.audit("DRY_RUN_APPROVED", tf, side, usd, "you", limit=price)
            self.db.insert("orders", ts=self.now(), tf=tf, slug=r["market"]["slug"], start=r["start"], side=side,
                           price=price, usd=usd, status="working")
            self.log("order", f"Limit order: buy {side.upper()} at {price * 100:.0f}c for ${usd:.2f}", tf)
            return self.audit("ACCEPTED_LIMIT", tf, side, usd, "you", limit=price)

    def cancel(self, oid=None):
        with self.lock:
            for o in self.db.q("SELECT * FROM orders WHERE status='working'"):
                if oid is None or o["id"] == oid:
                    self.db.update("orders", "id", o["id"], status="cancelled")
                    self.log("order", f"Cancelled limit order #{o['id']}", o["tf"])

    def kill(self, on):
        self.save_cfg(killed=bool(on))
        self.log("system", "KILL switch on: no new trades, selling everything" if on else "Kill switch off")
        if on:
            self.cancel()
            for t in self.db.q("SELECT id FROM trades WHERE status='open'"):
                try:
                    self.sell(t["id"], "kill switch")
                except Refused as e:
                    self.log("error", f"Trade #{t['id']} not sold: {e}")

    # ---------------------------------------------------------------- each tick
    def manage(self, now):
        for o in self.db.q("SELECT * FROM orders WHERE status='working'"):
            r = self.r.get(o["tf"])
            if not r or r["start"] != o["start"] or now > o["start"] + LEN[o["tf"]] - 5:
                self.db.update("orders", "id", o["id"], status="expired")
                self.log("order", f"Limit order #{o['id']} expired unfilled", o["tf"])
            elif r["book"] and r["book"][o["side"]]["asks"] and r["book"][o["side"]]["asks"][0][0] <= o["price"] + 1e-9:
                try:
                    self.buy(o["tf"], o["side"], o["usd"], "you", limit=o["price"], why="limit order")
                    self.db.update("orders", "id", o["id"], status="filled")
                except Refused as e:
                    self.db.update("orders", "id", o["id"], status="rejected")
                    self.log("error", f"Limit order #{o['id']} rejected: {e}", o["tf"])
        for t in self.db.q("SELECT * FROM trades WHERE status='open'"):
            r = self.r.get(t["tf"])
            if not r or r["start"] != t["start"] or not r["book"] or now - r["book"]["ts"] > MAX_AGE:
                continue
            bids = r["book"][t["side"]]["bids"]
            if not bids:
                continue
            bid, left = bids[0][0], t["start"] + LEN[t["tf"]] - now
            best = max(t["best"], bid)
            if best > t["best"]:
                self.db.update("trades", "id", t["id"], best=best)
            stop, take = self.ratchet(t, best, r["a"] or {})
            x = self.cfg["bot_exits" if t["source"] == "bot" else "my_exits"]
            why, floor = None, 0.0
            if self.cfg["auto_exit"]["on"] and bid <= stop + 1e-9:
                why = f"trailing stop at {stop * 100:.0f}c"
            elif self.cfg["auto_exit"]["on"] and bid >= take - 1e-9:
                why, floor = f"take profit at {take * 100:.0f}c", take
            elif x["stop"][0] and bid * 100 <= x["stop"][1]:
                why = "stop loss"
            elif x["take"][0] and bid * 100 >= x["take"][1] - 1e-9:
                why, floor = "auto-sell", x["take"][1] / 100
            elif x["trail"][0] and (best - bid) * 100 >= x["trail"][1] - 1e-9:
                why = "trailing stop"
            elif x["timed"][0] and left <= x["timed"][1]:
                why = "timed exit"
            if why:
                try:
                    self.sell(t["id"], why, floor)
                except Refused:
                    pass                                     # no buyers: try again next tick

    def ratchet(self, t, best, a):
        """Move a trade's stop and target. Both only ever go up: the new value is used only
        when it is higher than the one already stored, whatever the settings say by then."""
        c = self.cfg["auto_exit"]
        old = t["stop_px"] or 0.0, t["take_px"] or 0.0
        stop = max(old[0], best - c["trail"] / 100, 0.01)
        take = old[1] or min(0.99, t["entry"] + c["take"] / 100)
        if a.get("p") is not None and a.get("age", 99) < MAX_AGE:
            p = a["p"] if t["side"] == "up" else 1 - a["p"]
            take = max(take, min(0.99, p + c["lead"] / 100))
        if (stop, take) != old:
            self.db.update("trades", "id", t["id"], stop_px=stop, take_px=take)
        return stop, take

    def decide(self, tf, now):
        r = self.r[tf]
        side, G = self.gates(tf, now)
        room, why = self.room("bot", now)
        if not self.cfg["bot_on"]:
            why = "Bot is paused"
        elif not why and self.db.val("SELECT COUNT(*) FROM trades WHERE source='bot' AND slug=?", (r["market"] or {}).get("slug", "")):
            why = "One trade per round"
        elif not why and r.get("dry"):
            why = "Dry run: already logged this round"
        r["gates"], r["side"] = G + [["Guardrails", not why, why or f"up to ${room:.2f}"]], side
        a, left = r["a"] or {}, r["start"] + LEN[tf] - now
        self.test_exit(r, left)
        failed = [g[0] for g in r["gates"] if not g[1]]
        # Score every round at the same moment, traded or not, so learning isn't cherry-picked.
        if r["snap"] is None and side and r["saved"] and CHECK[tf] - 15 < left <= CHECK[tf] and G[0][1]:
            cost = a[side] + M.fee_per_share(a[side], self.fee_rate(r["market"])) if a.get(side) else None
            r["snap"] = {"x": a["x"], "p": a["p"], "p_start": a["p_start"], "p_learn": a["p_learn"], "p_market": (a["up"] + a["up_bid"]) / 2,
                         "side": side, "cost": cost, "failed": [f for f in failed if f != "Guardrails"], "cross": a["cross"],
                         "spread": a["spread"], "z": a["z"], "ls": M.lessons(self.candles, side, now),
                         "ask": a.get(side), "exit": None}
            self.db.update("rounds", "slug", r["market"]["slug"], snap=json.dumps(r["snap"]))
        if not failed and side:
            p = a["p"] if side == "up" else 1 - a["p"]
            ask = a[side]
            fee = M.fee_per_share(ask, self.fee_rate(r["market"]))
            kelly = (p - ask - fee) / (1 - ask - fee)
            usd = max(1.5, 0.25 * kelly * self.cash())          # quarter Kelly, then clamped by the guardrails
            try:
                self.buy(tf, side, usd, "bot", limit=ask + 0.01, expect=ask,
                         why=f"Win chance {p:.0%}, edge {a['edge_' + side] * 100:+.1f}c, Z {a['z']:+.1f}, {left:.0f}s left.")
                r["done"], r["dry"] = True, self.cfg["dry_run"]
            except Refused as e:
                self.log("error", f"Bot order not filled: {e}", tf)
        if left < self.cfg["win_" + tf][0] and not r["done"]:
            r["done"] = True
            bad = [f"{g[0]} ({g[2]})" for g in r["gates"] if not g[1] and g[0] != "Entry window"]
            self.log("skip", "Skipped: " + ("; ".join(bad[:3]) if bad else "setup came too late"), tf)

    def test_exit(self, r, left):
        """The guide's exit experiment, on paper of paper: after every scored round, would selling
        at +10c or -7c have beaten holding to the end? Uses the real buyers' price."""
        s, b = r["snap"], r["book"]
        if not s or not s.get("ask") or s.get("exit") is not None or not b or left < 5 or self.now() - b["ts"] > MAX_AGE:
            return
        bids = b[s["side"]]["bids"]
        if bids and not s["ask"] - 0.07 + 1e-9 < bids[0][0] < s["ask"] + 0.10 - 1e-9:
            s["exit"] = bids[0][0] - M.fee_per_share(bids[0][0], self.fee_rate(r["market"]))
            self.db.update("rounds", "slug", r["market"]["slug"], snap=json.dumps(s))

    def settle(self, now):
        todo = [x for x in self.db.q("SELECT slug,market,start,tf FROM rounds WHERE outcome IS NULL UNION "
                                     "SELECT slug,market,start,tf FROM trades WHERE status='open' OR outcome IS NULL")
                if now > x["start"] + LEN[x["tf"]] + 3 and self.retry.get(x["slug"], (0, 0))[0] <= now]
        seen = {x["slug"]: x for x in todo}
        todo = sorted(seen.values(), key=lambda x: -x["start"])[:6]
        jobs = [(x, self.pool.submit(self._safe, "Results", self.venue.outcome, json.loads(x["market"]))) for x in todo]
        for x, f in jobs:
            out = f.result()
            if out not in ("up", "down", "split"):
                k = self.retry.get(x["slug"], (0, 0))[1]
                self.retry[x["slug"]] = (now + min(600, 5 * 2 ** k), k + 1)
                continue
            with self.lock:
                self._settle_round(x["slug"], x["tf"], out, self.now())

    def _settle_round(self, slug, tf, out, now):
        for t in self.db.q("SELECT * FROM trades WHERE slug=? AND outcome IS NULL", slug):
            win = 0.5 if out == "split" else float(t["side"] == out)
            self.db.update("trades", "id", t["id"], outcome=out, hold_pnl=t["qty"] * win - t["cost"] - t["fee_in"])
            if t["status"] == "open":
                t["proceeds"] += t["rem"] * win
                self.db.update("trades", "id", t["id"], proceeds=t["proceeds"])
                self._close(t, t["proceeds"] / t["qty"], f"settled {out.upper()}", now)
        r = self.db.one("SELECT * FROM rounds WHERE slug=? AND outcome IS NULL", slug)
        if not r:
            return
        if out == "split":                                   # void round: nothing to learn from
            self.db.c.execute("DELETE FROM rounds WHERE slug=?", (slug,))
            return
        self.db.update("rounds", "slug", slug, outcome=out)
        if r["snap"]:
            self.w = M.learn(self.w, json.loads(r["snap"])["x"], out == "up", self.n)
            self.n += 1
            self.db.put("weights", self.w)
            self.db.put("learned", self.n)
            if self.n % 10 == 0:
                self.review()

    def review(self):
        """Use the learned weights only while they clearly beat both the starting ones and the market's own
        price, on rounds they had not seen when they made the forecast. Beating only the starting
        ones isn't enough: over two months of 2026 that made forecasts better and trades worse."""
        rows = [(json.loads(r["snap"]), r["outcome"] == "up") for r in
                self.db.q("SELECT snap,outcome FROM rounds WHERE snap IS NOT NULL AND outcome IS NOT NULL ORDER BY start DESC LIMIT 400")]
        if len(rows) < MIN_LEARN:
            return
        better = M.clearly_better([[(s[k] - y) ** 2 for k in ("p_learn", "p_start", "p_market")] for s, y in rows])
        if better != self.promoted:
            self.promoted = better
            self.db.put("promoted", better)
            self.log("learn", "Switched to the learned model: it has clearly beaten the market price on unseen rounds" if better
                     else "Went back to the starting model: the learned one isn't clearly beating the market price")

    def step(self):
        now = self.now()
        self.fetch(now)
        with self.lock:
            now = self.now()
            hist = list(self.hist)
            for tf in LEN:
                if self.r[tf]["start"] == int(now // LEN[tf] * LEN[tf]):
                    self.analyse(tf, now, hist)
            self.manage(now)
            for tf in LEN:
                if self.r[tf]["start"] == int(now // LEN[tf] * LEN[tf]):
                    self.decide(tf, now)
        self.settle(now)
        self.daily_task(now)

    def next_cycle(self):
        """When the bot's next entry window opens (or now, if one is open)."""
        now, out = self.now(), []
        for tf, ln in LEN.items():
            s, (lo, hi) = now // ln * ln, self.cfg["win_" + tf]
            out.append(now if s + ln - hi <= now <= s + ln - lo else s + ln - hi if now < s + ln - hi else s + 2 * ln - hi)
        return min(out)

    def run(self):
        while not self.stop:
            t = time.time()
            self._safe("Trading loop", self.step)
            time.sleep(max(0.05, self.tick_s - (time.time() - t)))
