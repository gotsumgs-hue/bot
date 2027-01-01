// Adds one Coinbase trade to per-minute buckets: Map<minute, {o,h,l,c,v}>.
export function addTrade(minutes, t, price, size) {
  const k = Math.floor(t / 60) * 60, b = minutes.get(k);
  if (b) { b.h = Math.max(b.h, price); b.l = Math.min(b.l, price); b.c = price; b.v += size; } else {
    minutes.set(k, { o: price, h: price, l: price, c: price, v: size });
    if (minutes.size > 180) minutes.delete(minutes.keys().next().value);
  }
}

// Lays live trades over downloaded candles, so the chart moves between downloads.
// Volume takes the larger figure: both sources count the same trades, so adding would double it.
export function mergeTicks(bars, minutes, size, price, now) {
  const out = bars.map((b) => ({ ...b }));
  if (size >= 60 && out.length) {
    const from = out.at(-1).t, sums = new Map();
    for (const [t, m] of minutes) {
      const k = Math.floor(t / size) * size;
      if (k < from) continue;
      let b = out.find((x) => x.t === k);
      if (!b) { b = { t: k, o: m.o, h: m.h, l: m.l, c: m.c, v: 0 }; out.push(b); }
      b.h = Math.max(b.h, m.h); b.l = Math.min(b.l, m.l); b.c = m.c;
      sums.set(b, (sums.get(b) || 0) + m.v);
    }
    for (const [b, v] of sums) b.v = Math.max(b.v, v);
    out.sort((x, y) => x.t - y.t);
  }
  const last = out.at(-1);
  if (last && price != null && now != null) {
    const k = Math.floor(now / size) * size;
    if (k > last.t) out.push({ t: k, o: last.c, h: Math.max(last.c, price), l: Math.min(last.c, price), c: price, v: 0 });
    else { last.c = price; last.h = Math.max(last.h, price); last.l = Math.min(last.l, price); }
  }
  return out;
}
