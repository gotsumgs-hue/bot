"""Blind test: trade past months as if they were happening now.

    python -m tools.blind r1.json r2.json ...        files saved by: python -m tools.replay --save

Everything runs in time order. The bot sees only prices up to the moment it decides, and learns
from a round only after that round has finished. It starts as new, with $100 and today's rules.
"""
import json
import math
import sys
from collections import defaultdict

from bot import model as M
from bot.clock import et_day
from bot.engine import CHECK, DEFAULTS, LEN, MIN_LEARN, PRACTICE_LIMITS
from tools.replay import NEW, OLD, mean, prepare, trade

# What the bot knew before it had seen any of these months.
START = {"bias": 0.0, "fair": 0.6, "market": 0.4, "momentum": 0.0, "flow": 0.0, "book": 0.0}


def hourly_moves(C):
    """Bitcoin's range in each hour, as % of price."""
    h = defaultdict(list)
    for t, (lo, hi, _, _) in C.items():
        h[t // 3600].append((lo, hi))
    return {k: (max(x[1] for x in v) / min(x[0] for x in v) - 1) * 100 for k, v in h.items() if len(v) > 50}


def market(moves, t):
    """How wild the last full hour was, compared only with the week before it."""
    k = int(t // 3600) - 1
    past = sorted(moves[i] for i in range(k - 168, k) if i in moves)
    if k not in moves or len(past) < 24:
        return None
    rank = sum(x < moves[k] for x in past) / len(past)
    return "Extreme (wildest 10%)" if rank >= .9 else "Busy" if rank >= .6 else "Normal" if rank >= .2 else "Quiet"


def run(data, moves, rule=NEW, learn=True, streak=DEFAULTS["streak"], skip=()):
    cash, w, n, recent, rows, trades, todo = 100.0, dict(START), 0, [], [], [], []
    today, spent, orders, row, rest, breaks, use = "", 0.0, 0, 0, 0, 0, False
    for r, pts in data:
        # Everything that finished before this round started is now known.
        for d in sorted([d for d in todo if d[0] <= r["s"]], key=lambda d: d[0]):
            todo.remove(d)
            _, x, up, t = d
            if x:
                a, b = M.predict(START, x), M.predict(w, x)
                rows.append((d[0], a, b, 1 / (1 + math.exp(-x["market"])), up))
                recent = (recent + [[(v - up) ** 2 for v in (b, a, rows[-1][3])]])[-400:]
                w, n = M.learn(w, x, up, n), n + 1
                use = learn and len(recent) >= MIN_LEARN and M.clearly_better(recent)
            if t:
                cash += t["pnl"]
                spent += min(0, t["pnl"]) if t["day"] == today else 0
                row = 0 if t["pnl"] > 0 else row + 1
                if streak["on"] and row >= streak["losses"]:
                    rest, row, breaks = d[0] + streak["hours"] * 3600, 0, breaks + 1
        if et_day(r["s"]) != today:
            today, spent, orders = et_day(r["s"]), 0.0, 0
        # The moment every round is scored at, traded or not.
        at = min(pts, key=lambda p: abs(p["left"] - CHECK[r["tf"]]), default=None)
        view = [{**p, "p": M.predict(w if use else START, p["x"])} for p in pts]
        t, kind = trade(r, view, rule), market(moves, r["s"])
        room = min(PRACTICE_LIMITS["max_notional_usd"], PRACTICE_LIMITS["max_daily_loss_usd"] + spent - sum(d[3]["usd"] for d in todo if d[3]), cash)
        if t and (r["s"] < rest or kind in skip or room < 1 or orders >= PRACTICE_LIMITS["max_orders_per_day"]):
            t = None
        if t:
            usd = min(room, max(1.5, t[3] * cash / 4))
            orders += 1
            t = {"t": t[0], "tf": r["tf"], "side": t[1], "r": t[2], "usd": usd, "pnl": usd * t[2], "market": kind, "day": today}
            trades.append(t)
        todo.append((r["s"] + LEN[r["tf"]], at and at["x"], r["up"], t))
    for d in todo:
        cash += d[3]["pnl"] if d[3] else 0
    return {"cash": cash, "trades": trades, "rows": rows, "w": w, "breaks": breaks}


def summary(ts):
    if not ts:
        return {"n": 0}
    r = [t["r"] for t in ts]
    m = mean(r)
    return {"n": len(ts), "win": mean([x > 0 for x in r]), "per": m, "err": 1.96 * math.sqrt(mean([(x - m) ** 2 for x in r]) / len(r)), "pnl": sum(t["pnl"] for t in ts)}


def show(name, s):
    print(f"  {name:28} " + (f"{s['n']:5} trades  {s['win']:4.0%} won  {s['per']:+6.1%} per $1 (give or take {s['err']:.1%})  {s['pnl']:+8.2f}" if s["n"] else "no trades"))


def drop(ts):
    top = tot = worst = 0.0
    for t in sorted(ts, key=lambda t: t["t"]):
        tot += t["pnl"]
        top = max(top, tot)
        worst = max(worst, top - tot)
    return worst


if __name__ == "__main__":
    R, C, files = {}, {}, [a for a in sys.argv[1:] if not a.startswith("--save=")]
    out = next((a[7:] for a in sys.argv[1:] if a.startswith("--save=")), None)
    for f in files:
        d = json.load(open(f))
        R.update({(r["tf"], r["s"]): r for r in d["R"]})
        C.update({int(k): v for k, v in d["C"].items()})
    data, moves = prepare({"R": list(R.values()), "C": C}), hourly_moves(C)
    print(f"{len(data)} rounds, {et_day(data[0][0]['s'])} to {et_day(data[-1][0]['s'])}")
    for name, kw in (("LEARNING ON (as the bot runs)", {}), ("learning off", {"learn": False}), ("no losing-streak break", {"streak": {"on": False}}),
                     ("without the 4c edge", {"rule": {**NEW, "min_edge": 0.0}}), ("first rules + break", {"rule": OLD}), ("first rules, no break", {"rule": OLD, "streak": {"on": False}}),
                     ("skip the wildest hours", {"skip": ("Extreme (wildest 10%)",)}), ("skip quiet hours", {"skip": ("Quiet",)})):
        x = run(data, moves, **kw)
        ts = x["trades"]
        print(f"\n{name}: $100 became ${x['cash']:.2f}, worst drop ${drop(ts):.2f}, breaks {x['breaks']}")
        show("all", summary(ts))
        if not kw:
            first = x
            for k in ("market", "tf"):
                for v in sorted({str(t[k]) for t in ts}):
                    show(v, summary([t for t in ts if str(t[k]) == v]))
            for m in sorted({t["day"][:7] for t in ts}):
                show(m, summary([t for t in ts if t["day"][:7] == m]))
    print("\nForecast error (lower is better), each made before the result was known")
    for m in sorted({et_day(r[0])[:7] for r in first["rows"]}) + [""]:
        v = [r for r in first["rows"] if et_day(r[0]).startswith(m)]
        print(f"  {m or 'all':8} starting {mean([(r[1] - r[4]) ** 2 for r in v]):.5f}  learned {mean([(r[2] - r[4]) ** 2 for r in v]):.5f}  market {mean([(r[3] - r[4]) ** 2 for r in v]):.5f}  ({len(v)})")
    print("Learned weights:", {k: round(v, 3) for k, v in first["w"].items()})

    # Train on the first half only, freeze it, then grade it on the second half.
    half = len(data) // 2
    w = run(data[:half], moves)["w"]
    grade = lambda w, part: mean([(M.predict(w, at["x"]) - r["up"]) ** 2 for r, pts in part if pts
                                  for at in [min(pts, key=lambda p: abs(p["left"] - CHECK[r["tf"]]))]])
    print(f"Frozen after the first half, graded on the second: starting {grade(START, data[half:]):.5f}, learned {grade(w, data[half:]):.5f}", {k: round(v, 3) for k, v in w.items()})
    if out:
        ts = first["trades"]
        part = lambda key: [{"name": v, **summary([t for t in ts if t[key] == v])} for v in sorted({t[key] for t in ts if t[key]})]
        json.dump({"from": et_day(data[0][0]["s"]), "to": et_day(data[-1][0]["s"]), "rounds": len(data), "cash": first["cash"], "drop": drop(ts), "breaks": first["breaks"],
                   "all": summary(ts), "market": part("market"), "tf": part("tf"), "month": [{"name": m, **summary([t for t in ts if t["day"][:7] == m])} for m in sorted({t["day"][:7] for t in ts})],
                   "error": {k: mean([(r[i] - r[4]) ** 2 for r in first["rows"]]) for k, i in (("starting", 1), ("learned", 2), ("market", 3))}}, open(out, "w"), indent=1)
