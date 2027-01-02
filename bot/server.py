"""Local web server. Listens on this computer only."""
import argparse
import csv
import io
import json
import os
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import feeds, stats
from .account import Account
from .clock import et, et_day, session
from .engine import LEN, Blocked, Engine, Refused
from .model import context
from .store import Store

ROOT = Path(__file__).resolve().parent.parent
TYPES = {".woff2": "font/woff2", ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml"}
BUILD = (ROOT / "VERSION").read_text().strip() if (ROOT / "VERSION").exists() else "from source"
VERSION = os.urandom(6).hex()      # new on every start: an open page reloads itself when this changes
GRAN = {60, 300, 3600, 86400}
_candles = {}
PCT = {"min_prob": (0.5, 0.99), "min_edge": (-0.05, 0.3), "min_z": (0, 4), "max_spread": (0.01, 0.1), "max_crosses": (0, 50)}


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows, address reuse would let two copies of the bot share the port.
    allow_reuse_address = os.name != "nt"


def live(e, tf, acct):
    now = e.now()
    with e.lock:
        r = e.r.get(tf) or {}
        a = {k: v for k, v in (r.get("a") or {}).items() if k != "x"}
        t0 = now - LEN[tf] - 120
        px, last = [], 0
        for t, p in e.hist:
            if t >= t0 and (int(t) != last):
                px.append([round(t, 1), p])
                last = int(t)
        if a.get("own"):                     # show everything on the settlement index's scale
            shift = a["line"] - a["own"]
            a["spot"] += shift
            px = [[t, p + shift] for t, p in px]
        ops = e.db.q("SELECT id,source,tf,start,side,qty,rem,entry,cost,fee_in,fee_out,proceeds,ts_open,stop_px,take_px FROM trades WHERE status='open'")
        for o in ops:
            b = (e.r.get(o["tf"]) or {})
            bids = b["book"][o["side"]]["bids"] if b.get("book") and b["start"] == o["start"] else []
            o["bid"], o["waiting"] = (bids[0][0] if bids else None), now >= o["start"] + LEN[o["tf"]]
        room, why = e.room("you", now)
        closed = stats.closed(e.db)
        return {"now": now, "et": et(now).strftime("%a %b %d, %I:%M:%S %p"), "venue": e.venue.name, "demo": e.venue.name == "Simulated",
                "account": acct.state["state"], "cash": e.cash(), "start_cash": e.guard["start_balance_usd"], "day": e.day_pnl(now), "session": session(now),
                "tf": tf, "start": r.get("start"), "len": LEN[tf], "a": a, "call": r.get("call"), "gates": r.get("gates", []), "side": r.get("side"),
                "book": r.get("book"), "px": px, "ctx": context(e.candles),
                "tape": [[t[1], t[2], t[3], t[4]] for t in list(e.tape)[-25:]][::-1], "open": ops, "fee": e.fee_rate(r.get("market")), "room": room, "room_why": why,
                "orders": e.db.q("SELECT * FROM orders WHERE status='working'"), "errors": e.errors, "cfg": e.cfg, "guard": e.limits(), "version": VERSION, "build": BUILD, "break_until": e.on_break(e.now()), "streak": e.losing_streak(), "clock_off": 0 if e.now is not feeds.now else round(feeds.pc_clock_off(), 1),
                "bot_today": e.db.val("SELECT COUNT(*) FROM trades WHERE source='bot' AND day_open=?", et_day(now)),
                "marks": e.db.q("SELECT id,tf,ts_open,ts_close,side,source,cost,pnl FROM trades ORDER BY id DESC LIMIT 60"),
                # Realized results, newest first. The win animation keys off these, never off order submission.
                "closes": e.db.q("SELECT id,pnl,ts_close,source,tf,side FROM trades WHERE status='closed' ORDER BY ts_close DESC LIMIT 20"),
                "next_cycle": e.next_cycle(), "price_ok": now - e.price_ok < 10,
                "sum": stats.summary(closed), "sum_bot": stats.summary([t for t in closed if t["source"] == "bot"]),
                "recent": e.db.q("SELECT * FROM events ORDER BY id DESC LIMIT 80")}


def trades(e):
    return e.db.q("SELECT id,source,tf,side,qty,entry,cost,fee_in+fee_out AS fees,slip,ts_open,ts_close,day,exit_px,reason,status,pnl,"
                  "hold_pnl,prob,why,session,stop_px,take_px FROM trades ORDER BY id DESC LIMIT 2000")


def settings(e, d):
    kw = {}
    for k, v in d.items():
        if k == "mode":
            e.set_mode(v)
            e.log("system", "Practice mode: looser rules and limits, so there are more trades to learn from" if v == "practice"
                  else "Strict mode: the guide's full checklist and the original limits")
        elif k == "streak":
            c = {**e.cfg["streak"], **v}
            kw[k] = {"on": bool(c["on"]), "losses": int(min(50, max(2, float(c["losses"])))), "hours": min(48, max(0.25, float(c["hours"])))}
        elif k == "auto_exit":
            c = {**e.cfg["auto_exit"], **v}
            kw[k] = {"on": bool(c["on"]), **{n: min(hi, max(lo, float(c[n]))) for n, lo, hi in (("trail", 1, 50), ("take", 1, 90), ("lead", 0, 30))}}
        elif k in ("bot_on", "dry_run", "moon_filter"):
            kw[k] = bool(v)
        elif k in PCT:
            kw[k] = min(PCT[k][1], max(PCT[k][0], float(v)))
        elif k in ("win_5m", "win_15m", "win_1h"):
            lo, hi = sorted(int(x) for x in v)
            kw[k] = [max(5, lo), min(LEN[k[4:]] - 15, hi)]
        elif k in ("bot_exits", "my_exits"):
            kw[k] = {n: [bool(v[n][0]), min(99, max(1, float(v[n][1])))] for n in ("stop", "take", "trail", "timed")}
        else:
            raise Refused(f"Unknown setting {k}")
    if kw.get("dry_run"):
        e.cancel()                           # a waiting limit order must not fill during a dry run
    old = {k: e.cfg[k] for k in kw}
    e.save_cfg(**kw)
    for k in kw:
        if kw[k] != old[k]:
            e.log("system", ("Bot resumed" if kw[k] else "Bot paused") if k == "bot_on" else f"Dry run {'on: orders are checked and logged, not filled' if kw[k] else 'off'}" if k == "dry_run" else f"Setting {k}: {old[k]} -> {kw[k]}")


def guard_status(e):
    """GET /api/paper/guard/status"""
    g, now = e.limits(), e.now()
    room, why = e.room("bot", now)
    return {"mode": "paper", "rules": e.cfg["mode"], "allow_live": False, "armed": e.cfg["bot_on"] and not e.cfg["killed"], "dry_run": e.cfg["dry_run"],
            "killed": e.cfg["killed"], "max_notional_usd": g["max_notional_usd"], "max_daily_loss_usd": g["max_daily_loss_usd"],
            "max_orders_per_day": g["max_orders_per_day"], "cooldown_minutes": g["cooldown_minutes"], "day_pnl": e.day_pnl(now),
            "open_risk": e.open_risk(), "can_spend_usd": room, "blocked_reason": why or None, **e.guard_state()}


def submit(e, d):
    """POST /api/paper/orders/submit, same body and result as the original TradeGarage route."""
    sym, side = str(d["symbol"]).upper(), str(d["side"]).lower()
    tf = {"BTC-UPDOWN-5M": "5m", "BTC-UPDOWN-15M": "15m", "BTC-UPDOWN-1H": "1h"}.get(sym)
    if not tf or side not in ("up", "down"):
        return {"status": "REJECTED", "dry_run": bool(d.get("dry_run")), "order": d, "reasons": [
            "This engine trades BTC-UPDOWN-5M, -15M and -1H with side up or down. BTC/USD orders belong to the Alpaca backend."]}
    usd = float(d["notional_usd"])
    if not usd >= 1:
        raise Refused("The smallest order is $1")
    with e.lock:
        was = e.cfg["dry_run"]
        try:
            e.cfg["dry_run"] = was or bool(d.get("dry_run"))      # a request can ask for a dry run, never switch one off
            if d.get("limit"):
                return e.place_limit(tf, side, float(d["limit"]), usd)
            return e.buy(tf, side, usd, "you", expect=float(d["expect"]) if d.get("expect") else None, why="Manual trade.")
        except Blocked as x:
            return {"status": "BLOCKED_GUARDRAIL", "dry_run": e.cfg["dry_run"], "reasons": [str(x)], "order": d}
        finally:
            e.cfg["dry_run"] = was


def candles(e, g):
    at, rows = _candles.get(g, (0, []))
    if e.now() - at > 15:
        rows = e.price.candles(g)
        _candles[g] = (e.now(), rows)
    return rows[-300:]


def make_handler(e, port, acct=None):
    acct = acct or Account()
    seen = {"at": 0}
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, body, ctype="application/json", code=200, **h):
            if not isinstance(body, bytes):
                body = body.encode() if isinstance(body, str) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in h.items():
                self.send_header(k.replace("_", "-"), v)
            self.end_headers()
            self.wfile.write(body)

        def ok(self):
            # Stops other websites open in your browser from talking to the bot.
            o = self.headers.get("Origin")
            return self.headers.get("Host") in hosts and (o is None or urlsplit(o).netloc in hosts)

        def do_GET(self):
            if not self.ok():
                return self.send({"error": "forbidden"}, code=403)
            u = urlsplit(self.path)
            q = parse_qs(u.query)
            try:
                if u.path == "/api/ping":             # for the launcher: is it safe to restart, is a page open
                    return self.send({"version": VERSION, "open_trades": e.db.val("SELECT COUNT(*) FROM trades WHERE status='open'"),
                                      "page_seen": round(time.time() - seen["at"], 1)})
                if u.path == "/api/live":
                    seen["at"] = time.time()
                    tf = q.get("tf", ["5m"])[0]
                    return self.send(live(e, tf if tf in LEN else "5m", acct))
                if u.path == "/api/account":
                    return self.send(acct.state)
                if u.path == "/api/activity":
                    kind = q.get("kind", [""])[0]
                    return self.send(e.db.q("SELECT * FROM events WHERE ?='' OR kind=? ORDER BY id DESC LIMIT 400", kind, kind))
                if u.path == "/api/trades":
                    return self.send(trades(e))
                if u.path == "/api/trades.csv":
                    f, rows = io.StringIO(), trades(e)
                    if rows:
                        w = csv.DictWriter(f, rows[0].keys())
                        w.writeheader()
                        w.writerows(rows)
                    return self.send(f.getvalue(), "text/csv", Content_Disposition="attachment; filename=paper_trades.csv")
                if u.path == "/api/learning":
                    return self.send(stats.learning(e.db, e))
                if u.path == "/api/calendar":
                    return self.send({"today": et_day(e.now()), "days": stats.calendar(e.db)})
                if u.path == "/api/paper/guard/status":
                    return self.send(guard_status(e))
                if u.path == "/api/performance":
                    return self.send(stats.performance(e.db, e.guard["start_balance_usd"]))
                if u.path == "/api/candles":
                    g = int(q.get("g", ["60"])[0])
                    try:
                        return self.send(candles(e, g if g in GRAN else 60))
                    except RuntimeError as x:
                        return self.send({"error": str(x)}, code=503)
                if u.path == "/api/ready":
                    return self.send(stats.readiness(e.db, e.guard["start_balance_usd"]))
                files = {"/" + f.relative_to(ROOT / "web").as_posix(): f for f in (ROOT / "web").rglob("*") if f.is_file()}
                f = files["/index.html" if u.path == "/" else u.path]
                return self.send(f.read_bytes(), TYPES[f.suffix])
            except KeyError:
                self.send({"error": "not found"}, code=404)
            except (BrokenPipeError, ConnectionError):
                pass

        def do_POST(self):
            if not self.ok() or "application/json" not in self.headers.get("Content-Type", ""):
                return self.send({"error": "forbidden"}, code=403)
            try:
                d = json.loads(self.rfile.read(min(65536, int(self.headers.get("Content-Length", 0)))) or "{}")
                p = self.path
                if p == "/api/paper/orders/submit":
                    return self.send(submit(e, d))
                if p == "/api/buy":
                    usd = float(d["usd"])
                    if not usd >= 1:
                        raise Refused("The smallest order is $1")
                    if d.get("limit"):
                        e.place_limit(d["tf"], d["side"], float(d["limit"]), usd)
                    else:
                        e.buy(d["tf"], d["side"], usd, "you", expect=float(d["expect"]) if d.get("expect") else None, why="Manual trade.")
                elif p == "/api/sell":
                    e.sell(int(d["id"]), "you sold", frac=min(1, max(0.01, float(d.get("frac", 1)))))
                elif p == "/api/cancel":
                    e.cancel(d.get("id"))
                elif p == "/api/kill":
                    e.kill(d["on"])
                elif p == "/api/settings":
                    settings(e, d)
                else:
                    return self.send({"error": "not found"}, code=404)
                self.send({"ok": True})
            except Refused as x:
                self.send({"error": str(x)}, code=400)
            except (KeyError, ValueError, TypeError) as x:
                self.send({"error": f"Bad request: {x}"}, code=400)
    return H


def main():
    ap = argparse.ArgumentParser(description="Trade-Garage paper trading bot")
    ap.add_argument("--demo", action="store_true", help="made-up market, for learning the screen")
    ap.add_argument("--venue", choices=["us", "intl"], default="intl", help="intl: live prices. us: your account's venue, but public prices lag up to 30s")
    ap.add_argument("--speed", type=float, default=1, help="demo only: run the clock faster")
    ap.add_argument("--port", type=int, default=8600)
    ap.add_argument("--no-browser", action="store_true")
    o = ap.parse_args()
    guard = json.loads((ROOT / "config" / "guardrails.json").read_text())
    (ROOT / "data").mkdir(exist_ok=True)
    path = ROOT / "data" / ("demo.db" if o.demo else f"paper-{o.venue}.db")
    # Take the port first: a second copy must not trade alongside the first.
    try:
        srv = Server(("127.0.0.1", o.port), BaseHTTPRequestHandler)
    except OSError:
        raise SystemExit(f"Port {o.port} is busy. The bot may already be running: open http://127.0.0.1:{o.port}")
    if o.demo:
        for s in ("", "-wal", "-shm"):
            Path(str(path) + s).unlink(missing_ok=True)
        d = feeds.Demo(o.speed)
        e = Engine(Store(path), d, d, guard, d.now, max(0.1, 1 / o.speed), ROOT / "data" / "demo-logs")
    else:
        try:
            feeds.sync_clock()
            if abs(feeds.pc_clock_off()) > 2:
                print(f"  This computer's clock is {abs(feeds.pc_clock_off()):.0f} seconds off. The bot is using the real time instead.")
        except RuntimeError as x:
            print(f"  Couldn't check the time yet ({x}). Trying again shortly.")
        e = Engine(Store(path), feeds.Coinbase(), feeds.PolymarketUS() if o.venue == "us" else feeds.Polymarket(), guard, logs=ROOT / "logs")
    acct = Account()
    if o.demo:
        acct.state = {"state": "demo"}
    else:
        threading.Thread(target=acct.run, daemon=True).start()
    srv.RequestHandlerClass = make_handler(e, o.port, acct)
    threading.Thread(target=e.run, daemon=True).start()
    url = f"http://127.0.0.1:{o.port}"
    print(f"\n  Paper trading bot running at {url}\n  Keep this window open. Press Ctrl+C to stop.\n")
    if not o.no_browser:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        e.stop = True
        print("Stopped. Everything is saved.")


if __name__ == "__main__":
    main()
