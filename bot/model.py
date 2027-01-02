"""Probability model, indicators and the online learner."""
import math

from .moon import moon

FEATURES = ["fair", "market", "momentum", "flow", "book"]
# Starting point: trust distance-to-line and the market's own price about equally.
PRIOR = {"bias": 0.0, "fair": 0.6, "market": 0.4, "momentum": 0.0, "flow": 0.0, "book": 0.0}


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def logit(p):
    p = clamp(p, 0.005, 0.995)
    return math.log(p / (1 - p))


def sigmoid(x):
    return 1 / (1 + math.exp(-clamp(x, -30, 30)))


def phi(z):
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def fee_per_share(price, rate):
    return rate * price * (1 - price)


def price_at(hist, t):
    """Last known price at or before t. hist is a time-sorted list of (ts, px)."""
    lo, hi = 0, len(hist)
    while lo < hi:
        m = (lo + hi) // 2
        if hist[m][0] <= t:
            lo = m + 1
        else:
            hi = m
    return hist[lo - 1][1] if lo else None


def twap(hist, a, b, min_cover=0.9):
    """Time-weighted average over [a,b], or None without real data for that window.
    Missing data must never be papered over: it would create a fake line."""
    if b <= a or not hist or hist[0][0] > a + (b - a) * (1 - min_cover) + 1:
        return None
    pts = [p for p in hist if a < p[0] <= b]
    edges = [a] + [p[0] for p in pts] + [b]
    if max(y - x for x, y in zip(edges, edges[1:])) > 15:
        return None
    first = price_at(hist, a)
    tot, t, px = 0.0, a, first if first is not None else pts[0][1]
    for ts, p in pts:
        tot += px * (ts - t)
        t, px = ts, p
    return (tot + px * (b - t)) / (b - a)


def sigma_per_sec(hist, now, window=300, step=5):
    """Realised volatility in dollars per sqrt(second)."""
    px = [price_at(hist, now - i * step) for i in range(window // step + 1)]
    d = [a - b for a, b in zip(px, px[1:]) if a is not None and b is not None]
    if len(d) < 20:
        return None
    return max(math.sqrt(sum(x * x for x in d) / len(d) / step), hist[-1][1] * 1e-5)


def fair_up(spot, line, left, sigma, avg_so_far=None):
    """P(the final 60s average finishes at or above the line) -> (p, z, sd).

    The market settles on a 60-second average, so inside the last minute part of
    the answer is already locked in and a late spike counts for less than it looks."""
    left = max(left, 0.5)
    if left >= 60:
        mean, var = spot, sigma ** 2 * (left - 40)
    else:
        w = left / 60
        mean = w * spot + (1 - w) * (avg_so_far if avg_so_far is not None else spot)
        var = w * w * sigma ** 2 * left / 3
    # Our price feed is not the settlement feed. Over 285 real rounds the two typically
    # drifted $3.41 apart, which is a standard deviation of about 0.01% of the price.
    var += (spot * 1e-4) ** 2
    sd = math.sqrt(var)
    z = (mean - line) / sd
    return 0.5 + (phi(z) - 0.5) * 0.97, z, sd       # 3% haircut for fat tails


def predict(w, x):
    return clamp(sigmoid(w["bias"] + sum(w[k] * x[k] for k in FEATURES)), 0.01, 0.99)


# Where the learned model starts: what it had learned by the end of the two-month blind test. It beat
# the starting model on rounds it hadn't seen, but not the market, so it still has to earn its place.
SEED = {**PRIOR, "fair": 0.40, "market": 0.73}


def clearly_better(rows):
    """rows: (learned, starting, market) squared errors on unseen rounds. True only if the learned
    model's lead over each of the others is bigger than luck would explain (two standard errors)."""
    for k in (1, 2):
        d = [r[0] - r[k] for r in rows]
        m = sum(d) / len(d)
        if m + 2 * math.sqrt(sum((x - m) ** 2 for x in d) / len(d) / len(d)) >= 0:
            return False
    return True


def learn(w, x, up, n):
    """One small gradient step, pulled gently back to the prior so that a lucky
    streak cannot rewrite the model."""
    err = (1.0 if up else 0.0) - predict(w, x)
    lr = 0.05 / math.sqrt(1 + n / 200)
    out = {}
    for k in w:
        g = err * (1.0 if k == "bias" else clamp(x[k], -4, 4))
        out[k] = w[k] + lr * (g - 0.02 * (w[k] - PRIOR[k]))
    return out


# ---------- chart context (shown on screen, not voted into trades: the guide warns
# that RSI/MACD/EMA all restate the same price move)
def ema(v, n):
    a, e = 2 / (n + 1), v[0]
    for x in v[1:]:
        e += a * (x - e)
    return e


def context(c):
    """c: 1-minute candles [t,o,h,l,c,v]"""
    if len(c) < 30:
        return {}
    cl = [x[4] for x in c]
    d = [b - a for a, b in zip(cl[-15:], cl[-14:])]
    up, dn = sum(x for x in d if x > 0), -sum(x for x in d if x < 0)
    vol = sum(x[5] for x in c[-60:]) or 1
    tr = [max(b[2], a[4]) - min(b[3], a[4]) for a, b in zip(c[-15:], c[-14:])]
    macd = [ema(cl[:i], 12) - ema(cl[:i], 26) for i in range(len(cl) - 9, len(cl) + 1)]
    return {"ema9": ema(cl, 9), "ema21": ema(cl, 21), "rsi": 100 * up / ((up + dn) or 1),
            "vwap": sum((x[2] + x[3] + x[4]) / 3 * x[5] for x in c[-60:]) / vol,
            "atr": sum(tr) / len(tr), "macd_hist": macd[-1] - ema(macd, 9),
            "res": max(x[2] for x in c[-31:-1]), "sup": min(x[3] for x in c[-31:-1]),
            "dc_hi": max(x[2] for x in c[-16:-1]), "dc_lo": min(x[3] for x in c[-16:-1])}


def lessons(c, side, now):
    """The guide's chart lessons and the Moon video's rules, checked against one trade idea: True means the lesson
    supports it, False means it warns against it, None means it has nothing to say.
    They are recorded and scored, and do not decide trades until they prove useful.
    c: 1-minute candles [t,o,h,l,c,v], oldest first."""
    done = [x for x in c if x[0] + 60 <= now]            # finished candles only
    if len(done) < 35 or now - done[-1][0] > 300:
        return {}
    sg, cl, last = 1 if side == "up" else -1, [x[4] for x in done], c[-1][4]
    blocks = {}
    for t, _o, h, l, _c, _v in done:                     # 15-minute structure from the 1-minute candles
        b = blocks.setdefault(int(t // 900), [h, l, 0])
        b[0], b[1], b[2] = max(b[0], h), min(b[1], l), b[2] + 1
    full = [v for k, v in sorted(blocks.items()) if v[2] >= 13 and (k + 1) * 900 <= now]
    trend = 0
    if len(full) >= 2:
        (h0, l0, _), (h1, l1, _) = full[-2:]
        trend = 1 if h1 > h0 and l1 > l0 else -1 if h1 < h0 and l1 < l0 else 0
    vol = sum(x[5] for x in done[-60:])
    vwap = sum((x[2] + x[3] + x[4]) / 3 * x[5] for x in done[-60:]) / vol if vol else None
    avg20 = sum(x[5] for x in done[-21:-1]) / 20
    old, new = done[-35:-5], done[-5:]
    hi, lo = max(x[2] for x in old), min(x[3] for x in old)
    swept_up = max(x[2] for x in new) > hi and last < hi
    swept_dn = min(x[3] for x in new) < lo and last > lo
    fake = swept_up if side == "up" else swept_dn        # broke out our way, then fell back
    return {"15-minute trend": None if not trend else trend == sg, "9 EMA vs 21 EMA": (ema(cl, 9) - ema(cl, 21)) * sg > 0,
            "VWAP side": None if vwap is None else (last - vwap) * sg > 0, "Volume follow-through": done[-1][5] >= avg20,
            "No fakeout": False if fake else True if swept_up or swept_dn else None,
            "Moon phase (video)": None if moon(now)[1] is None else moon(now)[1] == side}
