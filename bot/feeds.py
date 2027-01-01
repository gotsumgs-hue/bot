"""Market data. Everything here is read-only and public. The only signed-in code is
account.py, which reads a balance; nothing in this project can send an order anywhere."""
import json
import math
import random
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from .model import fair_up

UA = {"User-Agent": "Mozilla/5.0 (paper-trading-client)", "Accept": "application/json"}
_pause = {}
skew = {}      # host -> how far the bot's time is from that server's, in seconds
_sync = None   # (Coinbase's time, this computer's stopwatch at that moment)


def now():
    """The real time. Taken from Coinbase and carried forward on a stopwatch, so a wrong or
    changing computer clock doesn't matter. Falls back to the computer's clock."""
    return _sync[0] + time.monotonic() - _sync[1] if _sync else time.time()


def sync_clock():
    global _sync
    t0 = time.monotonic()
    epoch = float(get_json("https://api.exchange.coinbase.com/time")["epoch"])
    t1 = time.monotonic()
    if t1 - t0 > 2:
        raise RuntimeError("the time check took too long")
    _sync = epoch, (t0 + t1) / 2
    skew.clear()
    return True


def pc_clock_off():
    """Seconds this computer's own clock is ahead (+) or behind (-)."""
    return time.time() - now()


class NotFound(RuntimeError):
    pass


def get_json(url, timeout=4):
    host = urllib.parse.urlsplit(url).netloc
    if _pause.get(host, 0) > time.time():
        raise RuntimeError(f"{host}: waiting after a rate limit")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
            if r.headers.get("Date"):
                skew[host] = now() - parsedate_to_datetime(r.headers["Date"]).timestamp() - 0.5
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 429:
            _pause[host] = time.time() + 10
        if e.code == 404:
            raise NotFound(f"{host}: HTTP 404") from None
        raise RuntimeError(f"{host}: HTTP {e.code}") from None
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise RuntimeError(f"{host}: {getattr(e, 'reason', e)}") from None


def _list(v):
    return json.loads(v) if isinstance(v, str) else (v or [])


def mirror(levels):
    """A Down order is the other side of an Up order: ask(Down) = 1 - bid(Up)."""
    return [[round(1 - p, 4), q] for p, q in levels]


def make_book(bids, asks, ts):
    b = sorted(([float(p), float(q)] for p, q in bids), reverse=True)
    a = sorted([float(p), float(q)] for p, q in asks)
    return {"ts": ts, "up": {"bids": b, "asks": a}, "down": {"bids": mirror(a), "asks": mirror(b)}}


class Coinbase:
    """BTC-USD trades: gives price, volume and who was the aggressor."""
    base = "https://api.exchange.coinbase.com/products/BTC-USD"

    def trades(self, limit=100):
        out = []
        for t in get_json(f"{self.base}/trades?limit={limit}"):
            ts = datetime.fromisoformat(t["time"].replace("Z", "+00:00")).timestamp()
            # Coinbase reports the maker side, so "sell" means a buyer was aggressive.
            out.append((t["trade_id"], ts, float(t["price"]), float(t["size"]), 1 if t["side"] == "sell" else -1))
        return sorted(out)

    def candles(self, gran=60):
        return sorted([c[0], c[3], c[2], c[1], c[4], c[5]]
                      for c in get_json(f"{self.base}/candles?granularity={gran}"))


class PolymarketUS:
    """Polymarket US public data (no login). Settles on the average of 60 BRTI prices."""
    name, official_line = "Polymarket US", True
    base = "https://gateway.polymarket.us/v1"

    def market(self, tf, start):
        slug = f"cpc-btc-updown-{tf}-{datetime.fromtimestamp(start, timezone.utc):%Y-%m-%d-%H%Mz}"
        try:
            m = get_json(f"{self.base}/market/slug/{slug}")["market"]
        except NotFound:
            return None
        line = ((m.get("assetPriceTerms") or {}).get("priceToBeat") or {}).get("value")
        return {"slug": slug, "fee": m.get("feeCoefficient"), "line": float(line) if line else None}

    def book(self, m):
        b = get_json(f"{self.base}/markets/{m['slug']}/book")["marketData"]
        lv = lambda k: [(x["px"]["value"], x["qty"]) for x in b.get(k) or []]
        # The public feed can run up to 30 seconds behind, so use the exchange's own timestamp.
        ts = datetime.fromisoformat(b["transactTime"][:19] + "+00:00").timestamp()
        return make_book(lv("bids"), lv("offers"), ts)

    def outcome(self, m):
        try:
            s = get_json(f"{self.base}/markets/{m['slug']}/settlement").get("settlement")
        except NotFound:
            return None                                  # not published yet
        return None if s is None else {0.0: "down", 1.0: "up"}.get(float(s), "split")


class Polymarket:
    """International Polymarket's public books. Settles on a Chainlink 60s average."""
    name, official_line = "Polymarket (international)", False
    gamma, clob = "https://gamma-api.polymarket.com", "https://clob.polymarket.com"

    def market(self, tf, start):
        slug = f"btc-updown-{tf}-{start}"
        r = get_json(f"{self.gamma}/markets?slug={slug}")
        if not r:
            return None
        m = r[0]
        tok = dict(zip([o.lower() for o in _list(m["outcomes"])], _list(m["clobTokenIds"])))
        if "up" not in tok or "down" not in tok:
            return None
        fee = (m.get("feeSchedule") or {}).get("rate")
        return {"slug": slug, "cond": m["conditionId"], "up": tok["up"], "fee": fee}

    def book(self, m):
        b = get_json(f"{self.clob}/book?token_id={m['up']}")
        return make_book([(x["price"], x["size"]) for x in b["bids"]],
                         [(x["price"], x["size"]) for x in b["asks"]], int(b["timestamp"]) / 1000)

    def outcome(self, m):
        """Official result only. Never guessed from our own price feed."""
        r = get_json(f"{self.clob}/markets/{m['cond']}")
        for t in r.get("tokens", []):
            if t.get("winner"):
                return t["outcome"].lower()
        return None


class Demo:
    """Made-up market for learning the screen. Results here mean nothing about real trading."""
    name, official_line = "Simulated", False

    def __init__(self, speed=1, seed=None):
        self.speed, self.t0, self.r0 = speed, time.time(), time.time()
        self.rng = random.Random(seed)
        self.px = [(self.t0 - 2400, 47000.0)]
        self.tr, self.tid, self.drift = [], 0, 0.0
        self.now()

    def now(self):
        t = self.r0 + (time.time() - self.t0) * self.speed
        self._walk(t)
        return t

    def _walk(self, t):
        r = self.rng
        while self.px[-1][0] + 1 <= t:
            ts, p = self.px[-1]
            self.drift = 0.97 * self.drift + r.gauss(0, 0.25)
            step = self.drift * 0.5 + r.gauss(0, 4.5)
            self.px.append((ts + 1, p + step))
            self.tid += 1
            self.tr.append((self.tid, ts + 1, round(p + step, 2), abs(r.gauss(0, 0.3)) + 0.01,
                            1 if step + r.gauss(0, 4) > 0 else -1))
        if len(self.px) > 9000:
            self.px, self.tr = self.px[-6000:], self.tr[-6000:]

    def _avg(self, end, secs=60):
        v = [p for t, p in self.px if end - secs < t <= end]
        return sum(v) / len(v) if v else self.px[-1][1]

    def trades(self, limit=100):
        return self.tr[-max(limit, 20 * int(self.speed)):]

    def candles(self, gran=60):
        d = {}
        for _, t, p, q, _s in self.tr:
            k = int(t // gran * gran)
            c = d.setdefault(k, [k, p, p, p, p, 0])
            c[2], c[3], c[4], c[5] = max(c[2], p), min(c[3], p), p, c[5] + q
        return sorted(d.values())

    def market(self, tf, start):
        return {"slug": f"demo-btc-{tf}-{start}", "start": start, "len": {"5m": 300, "15m": 900, "1h": 3600}[tf], "fee": None}

    def book(self, m):
        now = self.now()
        left = m["start"] + m["len"] - now
        # Market makers here see the price a few seconds late and with some noise.
        lag = self.px[-6][1] if len(self.px) > 6 else self.px[-1][1]
        p, _, _ = fair_up(lag, self._avg(m["start"]), left, 5.0, self._avg(now, max(1, 60 - left)))
        mid = min(0.97, max(0.03, p + self.rng.gauss(0, 0.015)))
        bid = math.floor(mid * 100) / 100
        lv = lambda s: [(round(bid + (1 if s > 0 else 0) * 0.01 + s * i * 0.01, 2), self.rng.randint(20, 900)) for i in range(8)]
        ok = lambda L: [x for x in L if 0.01 <= x[0] <= 0.99]
        return make_book(ok(lv(-1)), ok(lv(1)), now)

    def outcome(self, m):
        end = m["start"] + m["len"]
        if self.now() < end + 5:
            return None
        return "up" if self._avg(end) >= self._avg(m["start"]) else "down"
