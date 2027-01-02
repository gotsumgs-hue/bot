"""Everything the Learning, Calendar and Go-live tabs report."""
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from .model import PRIOR


def summary(ts):
    n = len(ts)
    w = [t["pnl"] for t in ts if t["pnl"] > 0]
    l = [t["pnl"] for t in ts if t["pnl"] <= 0]
    eq = peak = dd = 0.0
    for t in ts:
        eq += t["pnl"]
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    return {"n": n, "wins": len(w), "win_rate": len(w) / n if n else None, "pnl": sum(w) + sum(l),
            "avg_win": sum(w) / len(w) if w else None, "avg_loss": sum(l) / len(l) if l else None,
            "fees": sum(t["fee_in"] + t["fee_out"] for t in ts), "drawdown": dd,
            "avg_entry": sum(t["entry"] for t in ts) / n if n else None}


def closed(db, source=None):
    return [t for t in db.q("SELECT * FROM trades WHERE status='closed' ORDER BY ts_close") if source in (None, t["source"])]


def rounds(db):
    out = []
    for r in db.q("SELECT * FROM rounds WHERE outcome IS NOT NULL ORDER BY start"):
        r["snap"] = json.loads(r["snap"]) if r["snap"] else None
        out.append(r)
    return out


def brier(rs, k):
    return sum((r["snap"][k] - (r["outcome"] == "up")) ** 2 for r in rs) / len(rs) if rs else None


def calibration(rs):
    b = defaultdict(list)
    for r in rs:
        p = r["snap"]["p"]
        b[min(9, int(p * 10))].append((p, r["outcome"] == "up"))
    return [{"said": sum(x[0] for x in v) / len(v), "was": sum(x[1] for x in v) / len(v), "n": len(v)} for _, v in sorted(b.items())]


def readiness(db, start):
    ts, rs = closed(db, "bot"), [r for r in rounds(db) if r["snap"]]
    s = summary(ts)
    n = s["n"]
    ret = [t["pnl"] / (t["cost"] + t["fee_in"]) for t in ts]
    lo = None
    if n >= 2:
        m = sum(ret) / n
        lo = m - 1.645 * math.sqrt(sum((x - m) ** 2 for x in ret) / (n - 1) / n)
    cal = calibration(rs)
    err = sum(abs(c["said"] - c["was"]) * c["n"] for c in cal) / len(rs) if rs else None
    wr = s["win_rate"]
    items = [
        ("Win rate is 80% or better", wr is not None and wr >= 0.8, f"{wr:.1%}" if wr is not None else "no trades yet"),
        ("At least 100 bot trades", n >= 100, f"{n} of 100"),
        ("Profitable after fees", s["pnl"] > 0, f"${s['pnl']:+.2f}"),
        ("Profit is unlikely to be luck", n >= 100 and lo is not None and lo > 0,
         f"cautious estimate {lo:+.1%} per trade" if lo is not None else "needs trades"),
        ("Worst drop stayed under 20%", n >= 100 and s["drawdown"] < 0.2 * start, f"${s['drawdown']:.2f}"),
        ("Forecasts match reality within 5 points", len(rs) >= 200 and err <= 0.05,
         f"off by {err * 100:.1f} points over {len(rs)} of 200 rounds" if err is not None else "needs 200 rounds"),
    ]
    return {"items": items, "ready": all(i[1] for i in items), "stats": s}


def blind():
    """Result of the last blind test on past months (tools/blind.py), shipped with the bot."""
    try:
        return json.loads((Path(__file__).parent / "blind_test.json").read_text())
    except (OSError, ValueError):
        return None


def losses(db, last=None):
    """Why the bot's losing trades lost, biggest cost first. last: only the newest few."""
    d = defaultdict(list)
    for t in [t for t in closed(db, "bot") if t["pnl"] <= 0][-(last or 10 ** 9):]:
        stopped = not t["reason"].startswith("settled")
        if not stopped:
            k = "Wrong side, held to the end"
        elif t["stop_px"] and t["exit_px"] is not None and t["exit_px"] < t["stop_px"] - 0.03:
            k = "Price jumped past the stop"
        elif t["outcome"] is None:
            k = "Sold at a loss, round not finished"
        else:
            k = "Sold early, but would have won" if t["outcome"] == t["side"] else "Sold early, and the stop saved money"
        d[k].append(t)
    return sorted(({"name": k, "n": len(v), "pnl": sum(t["pnl"] for t in v), "hold": sum(t["hold_pnl"] for t in v) if all(t["hold_pnl"] is not None for t in v) else None}
                   for k, v in d.items()), key=lambda x: x["pnl"])


def group(ts, key):
    d = defaultdict(list)
    for t in ts:
        d[key(t)].append(t)
    return [{"name": k, **{x: summary(v)[x] for x in ("n", "win_rate", "pnl", "avg_entry")}} for k, v in sorted(d.items())]


def learning(db, eng):
    allr = rounds(db)
    rs = [r for r in allr if r["snap"]]
    ts = closed(db, "bot")
    gates = defaultdict(list)
    for r in rs:
        s = r["snap"]
        if s["cost"]:
            win = r["outcome"] == s["side"]
            for f in s["failed"] or ["(passed everything)"]:
                gates[f].append((win, win - s["cost"]))
    audit = sorted(({"name": k, "n": len(v), "win": sum(x[0] for x in v) / len(v), "per_share": sum(x[1] for x in v) / len(v)}
                    for k, v in gates.items()), key=lambda x: -x["n"])
    tested = defaultdict(lambda: {True: [], False: []})
    hold, sold = [], []
    for r in rs:
        s = r["snap"]
        if s["cost"] and "ls" in s:
            win = r["outcome"] == s["side"]
            hold.append(win - s["cost"])
            sold.append((win if s["exit"] is None else s["exit"]) - s["cost"])
            for k, v in s["ls"].items():
                if v is not None:
                    tested[k][v].append(win - s["cost"])
    part = lambda v: {"n": len(v), "win": sum(x > 0 for x in v) / len(v) if v else None, "per_share": sum(v) / len(v) if v else None}
    guide = [{"name": k, "with": part(v[True]), "against": part(v[False])} for k, v in tested.items()]
    exits = {"n": len(hold), "hold": sum(hold) / len(hold), "sold": sum(sold) / len(sold)} if hold else None
    calls = [r for r in allr if r["start_call"]]
    call = sum(r["start_call"] == r["outcome"] for r in calls) / len(calls) if calls else None
    early = [t for t in closed(db) if t["hold_pnl"] is not None and not t["reason"].startswith("settled")]
    ses = defaultdict(list)
    for r in rs:
        ses[r["session"]].append(r)
    sess = [{"name": k, "n": len(v), "right": sum((r["snap"]["p"] >= .5) == (r["outcome"] == "up") for r in v) / len(v),
             "brier": brier(v, "p"), "cross": sum(r["snap"]["cross"] for r in v) / len(v),
             "spread": sum(r["snap"]["spread"] for r in v) / len(v)} for k, v in sorted(ses.items())]
    L = []
    if len(rs) < 30:
        L.append(f"Too early for conclusions: {len(rs)} rounds scored. Lessons start at 30, and stay tentative until a few hundred.")
    else:
        bs, bm = brier(rs, "p"), brier(rs, "p_market")
        d = [(r["snap"]["p_market"] - (r["outcome"] == "up")) ** 2 - (r["snap"]["p"] - (r["outcome"] == "up")) ** 2 for r in rs]
        se = math.sqrt(sum((x - (bm - bs)) ** 2 for x in d) / len(d)) / math.sqrt(len(d))
        clear = abs(bm - bs) > 1.96 * se
        word = ("more accurate than" if bs < bm else "less accurate than") if clear else "about as accurate as"
        L.append(f"Over {len(rs)} rounds the bot's forecasts were {word} the market price itself (error {bs:.3f} vs {bm:.3f}). "
                 + ("That is the first thing a real edge needs." if clear and bs < bm else
                    "Without better forecasts than the market, expect to lose the fees."))
        for a in audit:
            if a["n"] >= 30 and a["per_share"] > 0.02 and not a["name"].startswith("("):
                L.append(f"The \"{a['name']}\" rule may be too strict: rounds it blocked would have made {a['per_share'] * 100:+.1f}c a share ({a['n']} rounds).")
            elif a["n"] >= 30 and a["per_share"] < -0.02:
                L.append(f"The \"{a['name']}\" rule is earning its keep: rounds it blocked would have lost {-a['per_share'] * 100:.1f}c a share ({a['n']} rounds).")
        for g in guide:
            a, b = g["with"], g["against"]
            if min(a["n"], b["n"]) >= 30 and abs(a["per_share"] - b["per_share"]) > 0.05:
                good = a["per_share"] > b["per_share"]
                L.append(f"\"{g['name']}\" looks {'helpful' if good else 'unhelpful'} so far: {a['per_share'] * 100:+.1f}c a share when it agreed, "
                         f"{b['per_share'] * 100:+.1f}c when it didn't ({a['n'] + b['n']} rounds).")
        if exits and exits["n"] >= 30:
            L.append(f"Selling at +10c or -7c would have made {exits['sold'] * 100:+.1f}c a share, against {exits['hold'] * 100:+.1f}c for holding to the end ({exits['n']} rounds).")
        if len(calls) >= 30:
            L.append(f"The Start Call was right {call:.0%} of the time. " + ("Treat it as a coin flip." if call < 0.56 else "Useful context, but it ignores price."))
        late = next((s for s in sess if s["name"] == "4-7 PM ET" and s["n"] >= 30), None)
        if late:
            o = [r for r in rs if r["session"] != "4-7 PM ET"]
            if o:
                L.append(f"4-7 PM ET fakeouts: forecast error {late['brier']:.3f} in that window vs {brier(o, 'p'):.3f} the rest of the time.")
    if len(early) >= 10:
        d = sum(t["pnl"] - t["hold_pnl"] for t in early)
        L.append(f"Selling early {'made' if d > 0 else 'cost'} ${abs(d):.2f} compared with holding to the end ({len(early)} trades).")
    step = max(1, len(rs) // 120)
    curve, acc = [], defaultdict(float)
    for i, r in enumerate(rs, 1):
        for k in ("p", "p_market"):
            acc[k] += (r["snap"][k] - (r["outcome"] == "up")) ** 2
        if i >= 10 and (i % step == 0 or i == len(rs)):
            curve.append([i, acc["p"] / i, acc["p_market"] / i])
    return {"lessons": L, "rounds": len(rs), "promoted": eng.promoted, "weights": eng.w, "prior": PRIOR,
            "brier": {k: brier(rs, k) for k in ("p", "p_start", "p_learn", "p_market")}, "calibration": calibration(rs),
            "audit": audit, "guide": guide, "exits": exits, "sessions": sess, "start_call": {"n": len(calls), "right": call}, "curve": curve,
            "by_tf": group(ts, lambda t: t["tf"]), "by_side": group(ts, lambda t: t["side"].upper()),
            "losses": losses(db), "blind": blind(), "by_rules": group(ts, lambda t: t["rules"] or "Before this was recorded"),
            "by_exit": group(closed(db), lambda t: "settlement" if t["reason"].startswith("settled") else t["reason"].split(" at ")[0])}


def calendar(db):
    d = defaultdict(lambda: {"pnl": 0.0, "n": 0, "wins": 0, "bot": 0.0, "you": 0.0})
    for t in closed(db):
        x = d[t["day"]]
        x["pnl"] += t["pnl"]
        x["n"] += 1
        x["wins"] += t["pnl"] > 0
        x[t["source"]] += t["pnl"]
    return d


def performance(db, start):
    """Cumulative returns as % of the starting balance: [time, percent]."""
    def run(items):
        tot, out = 0.0, []
        for t, v in items:
            tot += v
            out.append([t, tot / start * 100])
        return out
    ts = closed(db)
    sig = []
    for r in rounds(db):
        s = r["snap"]
        if s and s["cost"]:                    # $1 on the bot's pick every round, no rules
            sig.append((r["start"] + {"5m": 300, "15m": 900, "1h": 3600}[r["tf"]], ((r["outcome"] == s["side"]) - s["cost"]) / s["cost"]))
    return {"all": run((t["ts_close"], t["pnl"]) for t in ts), "bot": run((t["ts_close"], t["pnl"]) for t in ts if t["source"] == "bot"),
            "signals": run(sorted(sig))}
