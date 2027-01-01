// points: [x, y][]  ->  candles of width `size`
export function toCandles(points, size) {
  const out = [];
  for (const [x, y] of points) {
    const t = Math.floor(x / size) * size;
    const b = out.at(-1);
    if (b && b.t === t) { b.h = Math.max(b.h, y); b.l = Math.min(b.l, y); b.c = y; continue; }
    const o = b ? b.c : y;
    out.push({ t, o, h: Math.max(o, y), l: Math.min(o, y), c: y, v: 0 });
  }
  return out;
}

export function ema(values, n) {
  const a = 2 / (n + 1);
  let e = values[0];
  return values.map((v) => (e += a * (v - e)));
}
