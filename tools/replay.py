"""Replay the bot's rules, and the Moon rules, over real Polymarket US rounds.

    python -m tools.replay --days 4                  about 90 seconds to download
    python -m tools.replay --days 4 --save r.json    keep the download;  --load r.json  reuse it

Prices come once a minute, so stops react later than in the live bot. Always look at the
"by chance" column: it is how often a made-up calendar or a shuffled result does as well.
"""
import argparse
import json
import math
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from bot import feeds, model as M
from bot.clock import session
from bot.engine import DEFAULTS, FEE, LEN, PRACTICE
from bot.moon import moon

OLD = {"min_prob": 0.65, "min_edge": 0.0, "trail": 10}
NEW = {"min_prob": PRACTICE["min_prob"], "min_edge": PRACTICE["min_edge"], "trail": DEFAULTS["auto_exit"]["trail"]}


def get(url):
    for i in range(4):
        try:
            return feeds.get_json(url, 8)
        except feeds.NotFound:
            return None
        except RuntimeError:
            time.sleep(1.5 + 2 * i)
    return None


def load(days, skip=0):
    us, end = feeds.PolymarketUS.base, int(time.time() // 3600 * 3600) - 3600 - int(skip * 86400)
    begin = end - int(days * 86400)

    def one(job):
        tf, s = job
        time.sleep(0.15)
        slug = f"cpc-btc-updown-{tf}-{datetime.fromtimestamp(s, timezone.utc):%Y-%m-%d-%H%Mz}"
        t = ((get(f"{us}/market/slug/{slug}") or {}).get("market") or {}).get("assetPriceTerms") or {}
        h = get(f"{us}/price-history?symbol={slug}&timestamp.startTimestamp={s}&timestamp.endTimestamp={s + LEN[tf]}&fidelity=1")
        if not h or not t.get("priceToBeat") or not t.get("settlementPrice"):
            return None
        return {"tf": tf, "s": s, "up": float(t["settlementPrice"]["value"]) >= float(t["priceToBeat"]["value"]),
                "px": [(x["timestamp"] + 60, x["longPrice"], x["shortPrice"]) for x in h["history"]]}

    with ThreadPoolExecutor(8) as p:
        rounds = [r for r in p.map(one, [(tf, s) for tf, n in LEN.items() for s in range(begin, end, n)]) if r]
    iso, candles = lambda z: datetime.fromtimestamp(z, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), {}
    for a in range(begin - 7200, end + 1, 15000):
        for c in get(f"{feeds.Coinbase.base}/candles?granularity=60&start={iso(a)}&end={iso(min(a + 14940, end))}") or []:
            candles[c[0]] = c[1:5]                 # low, high, open, close
        time.sleep(0.3)
    return {"R": rounds, "C": candles}


def prepare(d):
    C, out = {int(k): v for k, v in d["C"].items()}, []
    for r in sorted(d["R"], key=lambda r: r["s"]):
        first, pts = C.get(r["s"] - 60), []
        if not first:
            continue
        line = sum(first) / 4                        # same source as the price it is compared with
        for t, ua, da in r["px"]:
            left, c = r["s"] + LEN[r["tf"]] - t, C.get(t - 60)
            closes = [C[t - 60 * i][3] for i in range(1, 17) if t - 60 * i in C]
            if left < 1 or not c or len(closes) < 10 or not (0 < ua < 1 and 0 < da < 1):
                continue
            moves = [a - b for a, b in zip(closes, closes[1:])]
            f, z, _ = M.fair_up(c[3], line, left, max(0.5, math.sqrt(sum(x * x for x in moves) / len(moves) / 60)))
            x = {"fair": M.logit(f), "market": M.logit(M.clamp((ua + 1 - da) / 2, .01, .99)), "flow": 0, "book": 0,
                 "momentum": 0}
            pts.append({"t": t, "left": left, "up": ua, "down": da, "z": z, "mom": c[3] - c[2], "p": M.predict(M.PRIOR, x), "x": x})
        out.append((r, pts))
    return out


def trade(r, pts, rule):
    """(time, side, profit per $1 spent, Kelly share), or None if the rules never let the bot in."""
    lo, hi = PRACTICE["win_" + r["tf"]]
    for i, x in enumerate(pts):
        side = "up" if x["p"] >= 0.5 else "down"
        sg, win = (1, x["p"]) if side == "up" else (-1, 1 - x["p"])
        ask = x[side]
        cost = ask + M.fee_per_share(ask, FEE)
        if not (lo <= x["left"] <= hi and win >= rule["min_prob"] and win >= cost + rule["min_edge"] and x["z"] * sg >= PRACTICE["min_z"]
                and x["mom"] * sg > 0 and x["up"] + x["down"] - 1 <= PRACTICE["max_spread"] + 1e-9):
            continue
        back, best, stop, take = float(r["up"] == (side == "up")), ask, ask - rule["trail"] / 100, min(.99, ask + .12)
        for y in pts[i + 1:]:
            bid = 1 - y["down" if side == "up" else "up"]
            best = max(best, bid)
            stop, take = max(stop, best - rule["trail"] / 100), max(take, min(.99, (y["p"] if side == "up" else 1 - y["p"]) + .03))
            if bid <= stop + 1e-9 or bid >= take - 1e-9:
                back = bid - M.fee_per_share(bid, FEE)
                break
        return x["t"], side, back / cost - 1, (win - cost) / (1 - cost)
    return None


def mean(v):
    return sum(v) / len(v) if v else 0.0


def line(name, v, extra=""):
    if not v:
        return print(f"  {name:34} no trades")
    m = mean(v)
    print(f"  {name:34} {len(v):5} trades  {sum(x > 0 for x in v) / len(v):4.0%} won  {m:+6.1%} per $1  (give or take {1.96 * math.sqrt(mean([(x - m) ** 2 for x in v]) / len(v)):.1%}){extra}")


def report(data):
    days = (data[-1][0]["s"] - data[0][0]["s"]) / 86400
    print(f"{len(data)} real rounds over {days:.0f} days\n")
    shifts = [s / 2 for s in range(4, 56)]           # calendars that are 2 to 27.5 days wrong
    for name, rule in (("FIRST RULES: 65%+, 10c stop", OLD), ("TODAY'S RULES: {min_prob:.0%}+, {min_edge:.2f} edge, {trail}c stop".format(**NEW), NEW)):
        T = [(t, r["tf"]) for r, pts in data for t in [trade(r, pts, rule)] if t]
        v = [t[2] for t, _ in T]
        print(name)
        line("all trades", v)
        split = lambda sh: ([t[2] for t, _ in T if moon(t[0], sh)[1] == t[1]], [t[2] for t, _ in T if moon(t[0], sh)[1] not in (t[1], None)])
        yes, no = split(0)
        gap = mean(yes) - mean(no)
        fake = [mean(a) - mean(b) for a, b in map(split, shifts)]
        line("Moon agrees", yes)
        line("Moon disagrees", no, f"  by chance: {mean([g >= gap for g in fake]):.0%}")
        for title, key in (("round", lambda t, tf: tf), ("time of day", lambda t, tf: session(t[0])), ("side", lambda t, tf: t[1])):
            g = defaultdict(list)
            for t, tf in T:
                g[key(t, tf)].append(t[2])
            for k, x in sorted(g.items()):
                h = len(x) // 2
                line(f"{title}: {k}", x, f"  first half {mean(x[:h]):+.1%}, second {mean(x[h:]):+.1%}")
        print()
    print("MOON ALONE: buy its side a minute into every round in its hours, hold to the end")

    def alone(sh):
        v = []
        for r, pts in data:
            side = moon(r["s"], sh)[1]
            if side and pts:
                ask = pts[0][side]
                v.append((r["up"] == (side == "up")) / (ask + M.fee_per_share(ask, FEE)) - 1)
        return v
    v = alone(0)
    line("real Moon", v, f"  by chance: {mean([mean(alone(s)) >= mean(v) for s in shifts]):.0%}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, default=4)
    ap.add_argument("--skip", type=float, default=0, help="leave out this many of the newest days")
    ap.add_argument("--save")
    ap.add_argument("--load", nargs="+")
    o = ap.parse_args()
    d = {"R": [], "C": {}}
    for f in o.load or []:
        x = json.load(open(f))
        d["R"] += x["R"]
        d["C"].update(x["C"])
    if not o.load:
        d = load(o.days, o.skip)
    if o.save:
        json.dump(d, open(o.save, "w"))
    rows = prepare(d)
    report(rows) if rows else sys.exit("No rounds could be loaded.")
