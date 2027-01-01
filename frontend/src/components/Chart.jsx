import { useEffect, useRef, useState } from 'react';
import { toCandles } from '../lib/series.js';

const AXIS = 62, FOOT = 20, TOP = 12, FONT = '"Inter Variable", system-ui';
const RAIN = Array.from({ length: 30 }, (_, i) => ({ left: (i * 37) % 100, delay: -((i * 0.83) % 4), dur: 3.2 + ((i * 7) % 5) * 0.4 }));

function bill(g, x, y, w, h, up, c) {
  // Bull: a solid green note. Bear: a gold outline with stripes, so shape tells them apart too.
  g.strokeStyle = c; g.fillStyle = c;
  if (up) { g.fillRect(x, y, w, h); g.strokeStyle = '#d6f7df'; }
  else {
    g.save(); g.globalAlpha = 0.22; g.fillRect(x, y, w, h); g.globalAlpha = 1; g.beginPath(); g.rect(x, y, w, h); g.clip();
    g.beginPath(); for (let k = y - w; k < y + h; k += 5) { g.moveTo(x, k + w); g.lineTo(x + w, k); } g.stroke(); g.restore(); g.strokeRect(x + 0.5, y + 0.5, w - 1, Math.max(1, h - 1));
  }
  if (w >= 7 && h >= 9) {
    if (up) { g.lineWidth = 0.7; g.strokeRect(x + 2, y + 2, w - 4, h - 4); g.lineWidth = 1; }
    if (h >= 14) { g.fillStyle = up ? '#f2fff5' : '#fff3d0'; g.font = `700 ${Math.min(11, w)}px ${FONT}`; g.textAlign = 'center'; g.fillText('$', x + w / 2, y + h / 2); g.textAlign = 'left'; g.font = `11px ${FONT}`; }
  }
}

/* Draws one primary series as candles, area or line, plus optional extras.
   bars: [{t,o,h,l,c,v}] or points: [[x,y]] (turned into candles of `bucket` width when asked). */
export function Chart({ bars, points, bucket = 1, mode, theme, height: want = 280, lines = [], hline, markers = [], cone, domain, volume, xFmt, yFmt, name = 'Value', motion, tag, base }) {
  const cv = useRef(null), box = useRef(null);
  const [width, setWidth] = useState(0), [tall, setTall] = useState(0), [hover, setHover] = useState(null);
  useEffect(() => {
    const o = new ResizeObserver(([e]) => { setWidth(Math.floor(e.contentRect.width)); setTall(Math.floor(e.contentRect.height)); });
    o.observe(box.current);
    return () => o.disconnect();
  }, []);

  const height = want === 'fill' ? tall : want; // 'fill' takes whatever room the card has
  const T = theme.chart, V = theme.vars, size = bucket;
  const cs = bars || toCandles(points, size);
  const pts = bars ? bars.map((b) => [b.t + size / 2, b.c]) : points;
  const ok = pts.length > 0 && width > 120 && height > 60;
  let geo = null;
  if (ok) {
    const x0 = domain?.[0] ?? Math.min(cs[0].t, pts[0][0]), x1 = domain?.[1] ?? (mode === 'candle' ? cs.at(-1).t + size : pts.at(-1)[0]) + (pts.at(-1)[0] - x0) * 0.03 + 1e-6;
    const ys = [...(mode === 'candle' ? cs.flatMap((b) => [b.h, b.l]) : pts.map((p) => p[1])), ...lines.flatMap((l) => l.points.filter((p) => p[0] >= x0).map((p) => p[1]))];
    if (hline?.always) ys.push(hline.y);
    if (cone) ys.push(cone.y + cone.move, cone.y - cone.move);
    let lo = Math.min(...ys), hi = Math.max(...ys);
    const pad = (hi - lo) * 0.08 || Math.abs(hi) * 0.0005 || 1;
    lo -= pad; hi += pad;
    const w = width - AXIS, h = height - FOOT;
    geo = { x0, x1, lo, hi, w, h, X: (x) => ((x - x0) / (x1 - x0)) * w, Y: (y) => TOP + (1 - (y - lo) / (hi - lo)) * (h - TOP) };
  }
  const tipAt = geo && [geo.X(mode === 'candle' ? cs.at(-1).t + size / 2 : pts.at(-1)[0]), geo.Y(pts.at(-1)[1])];
  const foot = geo && (base == null ? geo.h : geo.Y(base)); // where the area fill ends
  const clip = geo && mode === 'area' && theme.rain && motion
    ? `polygon(${[...pts.filter((p) => p[0] >= geo.x0), null].map((p, i, a) => (p ? `${geo.X(p[0]).toFixed(1)}px ${geo.Y(p[1]).toFixed(1)}px` : `${geo.X(a[i - 1][0]).toFixed(1)}px ${foot}px, ${geo.X(a[0][0]).toFixed(1)}px ${foot}px`)).join(',')})` : null;

  useEffect(() => {
    if (!geo) return;
    const c = cv.current, r = devicePixelRatio || 1, g = c.getContext('2d'), { X, Y, w, h, lo, hi, x0, x1 } = geo;
    c.width = width * r; c.height = height * r; g.scale(r, r);
    g.font = `11px ${FONT}`; g.textBaseline = 'middle';
    const raw = (hi - lo) / Math.max(2, Math.min(6, h / 42)), mag = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 2.5, 5, 10].map((k) => k * mag).find((s) => s >= raw);
    g.strokeStyle = V.line; g.fillStyle = V.mut;
    for (let y = Math.ceil(lo / step) * step; y < hi; y += step) { g.globalAlpha = 0.5; g.beginPath(); g.moveTo(0, Y(y)); g.lineTo(w, Y(y)); g.stroke(); g.globalAlpha = 1; if (Math.abs(Y(y) - Y(pts.at(-1)[1])) > 15) g.fillText(yFmt(y, step), w + 8, Y(y)); }
    const n = Math.max(2, Math.min(8, Math.floor(w / 88)));
    g.textAlign = 'center';
    for (let i = 0; i < n; i++) { const k = (i + 0.5) / n; g.globalAlpha = 0.35; g.beginPath(); g.moveTo(w * k, 0); g.lineTo(w * k, h); g.stroke(); g.globalAlpha = 1; g.fillText(xFmt(x0 + (x1 - x0) * k), w * k, h + 12); }
    g.textAlign = 'left';

    g.save(); g.beginPath(); g.rect(0, 0, w, h); g.clip();
    if (volume?.bars) {
      const mx = Math.max(...cs.map((b) => b.v), 1e-9), bw = Math.max(1, X(cs[0].t + size) - X(cs[0].t) - 2);
      g.globalAlpha = 0.4;
      for (const b of cs) { g.fillStyle = b.c >= b.o ? T.bull : T.bear; const q = (b.v / mx) * h * 0.18; g.fillRect(X(b.t) + 1, h - q, bw, q); }
      g.globalAlpha = 1;
    }
    if (volume?.profile) {
      const N = 36, buy = Array(N).fill(0), sell = Array(N).fill(0); // volume by price: rising candles, then falling ones
      for (const b of cs) { const k = Math.floor((((b.h + b.l + b.c) / 3 - lo) / (hi - lo)) * N), s = b.c >= b.o ? buy : sell; if (s[k] != null) s[k] += b.v; }
      const mb = Math.max(...buy.map((v, k) => v + sell[k]), 1e-9), bh = (h - TOP) / N, full = w * 0.16;
      g.globalAlpha = 0.6;
      buy.forEach((v, k) => { const y = h - (k + 1) * bh, a = (v / mb) * full; g.fillStyle = T.profile[0]; g.fillRect(0, y + 0.5, a, bh - 1); g.fillStyle = T.profile[1]; g.fillRect(a, y + 0.5, (sell[k] / mb) * full, bh - 1); });
      g.globalAlpha = 1;
    }
    if (cone) {
      g.fillStyle = T.series[0]; g.globalAlpha = 0.14; g.beginPath(); g.moveTo(X(cone.t), Y(cone.y));
      for (let i = 1; i <= 24; i++) g.lineTo(X(cone.t + (cone.left * i) / 24), Y(cone.y + cone.move * Math.sqrt(i / 24)));
      for (let i = 24; i > 0; i--) g.lineTo(X(cone.t + (cone.left * i) / 24), Y(cone.y - cone.move * Math.sqrt(i / 24)));
      g.fill(); g.globalAlpha = 1;
    }
    const path = (p) => { g.beginPath(); p.forEach((q, i) => g[i ? 'lineTo' : 'moveTo'](X(q[0]), Y(q[1]))); };
    if (mode === 'candle') {
      const bw = Math.max(1, X(cs[0].t + size) - X(cs[0].t) - 2);
      for (const b of cs) {
        const up = b.c >= b.o, col = up ? T.bull : T.bear, x = X(b.t) + 1, y = Y(Math.max(b.o, b.c)), q = Math.max(1.5, Math.abs(Y(b.o) - Y(b.c)));
        g.strokeStyle = g.fillStyle = col;
        g.beginPath(); g.moveTo(x + bw / 2, Y(b.h)); g.lineTo(x + bw / 2, Y(b.l)); g.stroke();
        if (T.candle === 'bill') bill(g, x, y, bw, q, up, col); else g.fillRect(x, y, bw, q);
      }
    } else {
      if (mode === 'area') {
        const f = g.createLinearGradient(0, TOP, 0, h); f.addColorStop(0, `${T.series[0]}88`); f.addColorStop(1, `${T.series[0]}08`);
        path(pts); g.lineTo(X(pts.at(-1)[0]), foot); g.lineTo(X(pts[0][0]), foot); g.closePath(); g.fillStyle = f; g.fill();
      }
      path(pts); g.strokeStyle = T.series[0]; g.lineWidth = 2; g.lineJoin = 'round'; g.stroke(); g.lineWidth = 1;
    }
    for (const l of lines) {
      if (!l.points.length) continue;
      if (l.fill) for (const up of [true, false]) { // shade above and below zero
        g.save(); g.beginPath(); g.rect(0, up ? 0 : Y(0), w, up ? Y(0) : h); g.clip();
        path(l.points); g.lineTo(X(l.points.at(-1)[0]), Y(0)); g.lineTo(X(l.points[0][0]), Y(0)); g.closePath(); g.globalAlpha = 0.35; g.fillStyle = up ? T.bull : T.bear; g.fill(); g.restore();
      }
      path(l.points); g.strokeStyle = l.color; g.lineWidth = l.thin ? 1.3 : 2; g.stroke(); g.lineWidth = 1; }
    if (hline && hline.y > lo && hline.y < hi) {
      g.setLineDash([6, 4]); g.strokeStyle = V.ink; g.globalAlpha = 0.75; g.beginPath(); g.moveTo(0, Y(hline.y)); g.lineTo(w, Y(hline.y)); g.stroke(); g.setLineDash([]); g.globalAlpha = 1;
      if (hline.label) { const m = g.measureText(hline.label).width; g.fillStyle = V.card; g.globalAlpha = 0.85; g.fillRect(4, Y(hline.y) - 17, m + 8, 15); g.globalAlpha = 1; g.fillStyle = V.ink; g.fillText(hline.label, 8, Y(hline.y) - 9); }
    }
    if (tag) { const y = Y(pts.at(-1)[1]); g.setLineDash([2, 3]); g.strokeStyle = tag; g.beginPath(); g.moveTo(0, y); g.lineTo(w, y); g.stroke(); g.setLineDash([]); }
    const shown = markers.filter((m) => m.t >= x0 && m.t <= x1), labelled = new Set(shown.slice(-4));
    for (const m of shown) {
      let y = pts[0][1]; for (const p of pts) { if (p[0] - size / 2 > m.t) break; y = p[1]; }
      const x = X(m.t), dir = m.below ? 1 : -1, py = Y(y) + dir * 8;
      g.fillStyle = m.color; g.beginPath(); g.moveTo(x, py); g.lineTo(x - 5, py + dir * 7); g.lineTo(x + 5, py + dir * 7); g.fill();
      if (labelled.has(m)) {
        const [a, b] = m.label;
        g.font = `600 10px ${FONT}`; const tw = Math.max(g.measureText(a).width, g.measureText(b).width) + 14, bx = Math.min(w - tw - 2, Math.max(2, x - tw / 2)), by = Math.min(h - 31, Math.max(2, dir > 0 ? py + 6 : py - 35));
        g.beginPath(); g.roundRect(bx, by, tw, 29, 4); g.fill(); g.fillStyle = '#fff'; g.textAlign = 'center'; g.font = `700 10.5px ${FONT}`; g.fillText(a, bx + tw / 2, by + 9.5); g.font = `500 10px ${FONT}`; g.fillText(b, bx + tw / 2, by + 21); g.textAlign = 'left'; g.font = `11px ${FONT}`;
      }
    }
    if (hover != null && hover < w) { g.strokeStyle = V.mut; g.beginPath(); g.moveTo(hover, 0); g.lineTo(hover, h); g.stroke(); }
    g.restore();
    const last = pts.at(-1)[1]; g.fillStyle = tag || T.series[0]; g.beginPath(); g.roundRect(w + 3, Y(last) - 9, AXIS - 4, 18, 4); g.fill(); g.fillStyle = tag ? '#1b1405' : '#fff'; g.font = `600 11px ${FONT}`; g.fillText(yFmt(last, step / 10), w + 8, Y(last) + 0.5);
  });

  let info = null;
  if (geo && hover != null && hover < geo.w) {
    const x = geo.x0 + (hover / geo.w) * (geo.x1 - geo.x0);
    const near = (p) => p.reduce((a, b) => (Math.abs(b[0] - x) < Math.abs(a[0] - x) ? b : a));
    if (mode === 'candle') {
      const b = cs.find((k) => x >= k.t && x < k.t + size);
      if (b) info = [xFmt(b.t), `Open ${yFmt(b.o)}   High ${yFmt(b.h)}`, `Low ${yFmt(b.l)}   Close ${yFmt(b.c)}`, ...(volume ? [`Volume ${b.v.toFixed(2)} BTC`] : [])];
    } else { const p = near(pts); info = [xFmt(p[0]), `${name} ${yFmt(p[1])}`]; }
    if (info) lines.forEach((l) => l.points.length && info.push(`${l.name} ${yFmt(near(l.points)[1])}`));
  }
  const Tip = theme.Tip;
  return (
    <div className="chart" ref={box} style={{ height: want === 'fill' ? undefined : want }} data-fill={want === 'fill' || undefined} onMouseLeave={() => setHover(null)} onMouseMove={(e) => setHover(e.clientX - box.current.getBoundingClientRect().left)}>
      <canvas ref={cv} style={{ width: '100%', height }} role="img" aria-label={`${name} chart`} />
      {clip && <div className="area-rain" style={{ clipPath: clip, width: geo.w, height: geo.h }} aria-hidden="true">{RAIN.map((p, i) => <i key={i} style={{ left: `${p.left}%`, animationDelay: `${p.delay}s`, animationDuration: `${p.dur}s`, '--fall': `${height}px` }}>$</i>)}</div>}
      {tipAt && <span className="tip-badge" style={{ transform: `translate(${tipAt[0]}px,${tipAt[1]}px) translate(-50%,-50%)` }} aria-hidden="true"><Tip color={T.series[0]} /></span>}
      {info && <div className="chart-tip" style={{ left: hover > geo.w / 2 ? undefined : hover + 14, right: hover > geo.w / 2 ? width - hover + 14 : undefined }}>{info.map((s, i) => <div key={i}>{s}</div>)}</div>}
    </div>
  );
}
