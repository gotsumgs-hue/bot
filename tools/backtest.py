"""Replay the bot's 5-minute rules over recent real Polymarket US rounds.

    python -m tools.backtest --hours 6

Everything is real: Bitcoin prices (Coinbase), and lines, results and buy prices (Polymarket US).
Contract prices come once a minute, so the bot decides at 120 and 60 seconds left.
Order book depth and buy/sell flow aren't published for past rounds, so those two rules are left out.
"""
import argparse
import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from bot import feeds, model as M
from bot.engine import DEFAULTS as C, FEE

CB, US = feeds.Coinbase.base, feeds.PolymarketUS.base


def tries(fn, *a):
    for i in range(4):
        try:
            return fn(*a)
        except feeds.NotFound:
            return None
        except Exception:
            time.sleep(2 + 3 * i)
    return None


def page(after):
    time.sleep(0.5)                                  # stay under the public rate limit
    req = urllib.request.Request(f"{CB}/trades?limit=1000&after={after}", headers=feeds.UA)
    with urllib.request.urlopen(req, timeout=10) as r:
        d = json.load(r)
    return [(t["trade_id"], datetime.fromisoformat(t["time"].replace("Z", "+00:00")).timestamp(), float(t["price"])) for t in d]


def bitcoin(a, pool):
    """One price per second since a."""
    sec, at = {}, feeds.Coinbase().trades(1)[-1][0] + 1
    while True:
        pages = [x for x in pool.map(lambda i: tries(page, i), [at - 1000 * i for i in range(18)]) if x]
        if not pages:
            break
        for t in (t for pg in pages for t in pg):
            k = int(t[1]) + 1
            if k not in sec or sec[k][0] < t[0]:
                sec[k] = (t[0], t[2])
        at -= 18000
        first = min(t[1] for pg in pages for t in pg)
        print(f"  loading Bitcoin prices, {max(0, first - a) / 3600:.1f}h to go", file=sys.stderr, flush=True)
        if first < a:
            break
    out, prev = [], None
    for t in range(min(sec), max(sec) + 1):
        prev = sec[t][1] if t in sec else prev
        out.append((t, prev))
    return out


def contract(s):
    time.sleep(0.3)
    slug = f"cpc-btc-updown-5m-{datetime.fromtimestamp(s, timezone.utc):%Y-%m-%d-%H%Mz}"
    m = tries(feeds.get_json, f"{US}/market/slug/{slug}")
    h = tries(feeds.get_json, f"{US}/price-history?symbol={slug}&timestamp.startTimestamp={s}&timestamp.endTimestamp={s + 300}&fidelity=1")
    t = (m or {}).get("market", {}).get("assetPriceTerms") or {}
    if not h or not t.get("priceToBeat") or not t.get("settlementPrice"):
        return None
    line, fin = float(t["priceToBeat"]["value"]), float(t["settlementPrice"]["value"])
    # Each entry is labelled with the minute's start but holds the price at its END.
    return s, line, fin >= line, {x["timestamp"] + 60: (x["longPrice"], x["shortPrice"]) for x in h["history"]}


def load(hours):
    end = int(time.time() // 300 * 300) - 900
    starts = [end - 300 * i for i in range(1, int(hours * 12) + 1)][::-1]
    with ThreadPoolExecutor(3) as p1, ThreadPoolExecutor(6) as p2:
        rf = [p1.submit(contract, s) for s in starts]
        hist = bitcoin(starts[0] - 700, p2)
        rounds = [r for r in (f.result() for f in rf) if r]
    t0, rows = hist[0][0], []
    for s, line, up, px in rounds:
        for left in (120, 60):
            now = s + 300 - left
            h = hist[max(0, now - t0 - 700):now - t0 + 1]
            own, sig = M.twap(h, s - 60, s), M.sigma_per_sec(h, now)
            if own is None or sig is None or now not in px or h[-1][0] != now:
                continue
            spot = h[-1][1]
            fair, z, _ = M.fair_up(spot, own, left, sig)
            side = cross = 0
            for t, p in h:
                if t >= s and abs(p - own) >= 2:
                    k = 1 if p > own else -1
                    cross, side = cross + (side not in (0, k)), k
            ua, da = px[now]
            rows.append(dict(s=s, left=left, up=up, fair=fair, z=z, m30=spot - M.price_at(h, now - 30), m60=spot - M.price_at(h, now - 60),
                             cross=cross, ua=ua, da=da, gap=line - own))
    return rows


def report(rows):
    for r in rows:
        r["mkt"] = M.clamp((r["ua"] + 1 - r["da"]) / 2, .01, .99)
        r["p"] = M.predict(M.PRIOR, {"fair": M.logit(r["fair"]), "market": M.logit(r["mkt"]), "momentum": 0, "flow": 0, "book": 0})
    n = len({r["s"] for r in rows})
    gaps = sorted(r["gap"] for r in rows)
    mid = gaps[len(gaps) // 2]
    g = sorted(abs(x - mid) for x in gaps)
    print(f"{n} real rounds. Our line vs the official one: typically ${g[len(g) // 2]:.2f} apart, worst ${g[-1]:.2f}.")
    print("\nWhen the bot's forecast says X, how often is it right?")
    for lo, hi in ((.5, .6), (.6, .7), (.7, .8), (.8, .9), (.9, 1.01)):
        v = [r for r in rows if lo <= max(r["p"], 1 - r["p"]) < hi]
        if v:
            print(f"  says {sum(max(r['p'], 1 - r['p']) for r in v) / len(v):.0%}: right {sum((r['p'] >= .5) == r['up'] for r in v) / len(v):.0%} of {len(v)}")
    b = lambda k: sum((r[k] - r["up"]) ** 2 for r in rows) / len(rows)
    print(f"\nForecast error (lower is better): distance only {b('fair'):.4f}, bot {b('p'):.4f}, market price {b('mkt'):.4f}")
    print("\nOne trade per round at most, held to the result, after fees:")

    def test(name, ok):
        res, done = [], set()
        for r in sorted(rows, key=lambda r: (r["s"], -r["left"])):
            s = 1 if r["p"] >= .5 else -1
            p, ask = (r["p"], r["ua"]) if s > 0 else (1 - r["p"], r["da"])
            cost = ask + M.fee_per_share(ask, FEE)
            if r["s"] not in done and 0 < ask < 1 and ok(r, s, p, p - cost):
                done.add(r["s"])
                res.append((r["up"] == (s > 0), cost))
        if not res:
            return print(f"  {name}: no trades")
        w, c = sum(x[0] for x in res), sum(x[1] for x in res)
        print(f"  {name}: {len(res)} trades, {w / len(res):.0%} won, needed {c / len(res):.0%} to break even, {(w - c) / c:+.1%} on money spent")

    rules = lambda r, s, p: (p >= C["min_prob"] and r["z"] * s >= C["min_z"] and r["m30"] * s > 0 and r["m60"] * s > 0
                             and r["cross"] <= C["max_crosses"] and r["ua"] + r["da"] - 1 <= C["max_spread"] + 1e-9)
    test("Any round, favoured side", lambda r, s, p, e: True)
    test(f"Win chance {C['min_prob']:.0%}+, ignoring price", lambda r, s, p, e: p >= C["min_prob"])
    for e0 in (0, .02, .05):
        test(f"The bot's rules, edge {e0 * 100:.0f}c+", lambda r, s, p, e: rules(r, s, p) and e >= e0)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=6, help="a full day takes about 4 minutes to load")
    ap.add_argument("--save", help="write the per-round rows to this file")
    o = ap.parse_args()
    data = load(o.hours)
    if o.save:
        json.dump(data, open(o.save, "w"))
    report(data) if data else print("No rounds could be loaded. Check your internet connection.")
