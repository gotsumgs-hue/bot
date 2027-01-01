import { useMemo } from 'react';
import { useLocal } from '../hooks/useLocal.js';
import { useCoinbase } from '../hooks/useCoinbase.js';
import { usePoll } from '../hooks/usePoll.js';
import { clock, day, signed, usd, whole } from '../lib/format.js';
import { mergeTicks } from '../lib/ticks.js';
import { ema } from '../lib/series.js';
import { Chart } from './Chart.jsx';
import { ChartTypeSwitcher, useChartType } from './ChartTypeSwitcher.jsx';
import { ChartOptions, ExpandButton, useExpanded } from './PanelTools.jsx';
import { Card, Seg } from './ui.jsx';

const FRAMES = { round: 'Round', 60: '1m', 300: '5m', 3600: '1h', 86400: 'D' };

const OPTIONS = [['ema', 'Moving averages'], ['bars', 'Volume bars'], ['profile', 'Volume by price'], ['trades', 'Trade markers'], ['beat', 'Line to beat']];
const ALL = Object.fromEntries(OPTIONS.map(([k]) => [k, true]));

export function PriceChart({ live, tf, api, theme, motion, height = 300 }) {
  const [saved, setShow] = useLocal('price.show', ALL), show = { ...ALL, ...saved }, [big, setBig] = useExpanded();
  const [type, setType] = useChartType('price', 'candle');
  const [frame, setFrame] = useLocal('price.frame', '60');
  const round = frame === 'round', g = +frame;
  const { data, error } = usePoll(() => (round ? Promise.resolve([]) : api.candles(g)), 15000, [frame]);
  const a = live.a || {}, size = round ? (live.len === 300 ? 5 : 15) : g;
  const stream = useCoinbase(!live.demo); // every Coinbase trade, as it happens
  const shift = a.own ? a.line - a.own : 0, spot = stream.price ?? (a.spot == null ? null : a.spot - shift);

  const bars = useMemo(() => {
    if (round) {
      const out = [];
      for (const [t, p] of live.px) {
        if (t < live.start - 60) continue;
        const k = Math.floor(t / size) * size, b = out.at(-1);
        if (b && b.t === k) { b.h = Math.max(b.h, p); b.l = Math.min(b.l, p); b.c = p; } else { const o = b ? b.c : p; out.push({ t: k, o, h: Math.max(o, p), l: Math.min(o, p), c: p, v: 0 }); }
      }
      return out.length ? mergeTicks(out, stream.minutes, size, stream.price == null ? null : stream.price + shift, stream.at) : out;
    }
    const out = (data || []).slice(-(g === 60 ? 120 : 110)).map(([t, o, h, l, c, v]) => ({ t, o, h, l, c, v }));
    return mergeTicks(out, stream.minutes, g, spot, stream.at ?? live.now);
  }, [data, live, round, size, g, spot, shift, stream]);

  const T = theme.chart, closes = bars.map((b) => b.c);
  const line = (n, i) => ({ name: `EMA ${n}`, color: T.series[i], thin: true, points: closes.length > n ? ema(closes, n).map((v, k) => [bars[k].t + size / 2, v]) : [] });
  const markers = [...live.marks].reverse().flatMap((m) => [
    { t: m.ts_open, below: true, color: T.bull, label: ['BUY', `${m.side.toUpperCase()} ${usd(m.cost)}`] },
    ...(m.ts_close ? [{ t: m.ts_close, color: m.pnl > 0 ? T.bull : T.bear, label: [m.pnl > 0 ? 'WIN' : 'LOSS', usd(m.pnl, true)] }] : []),
  ]).sort((x, y) => x.t - y.t);
  const b = bars.at(-1), f = bars[0], turnover = bars.reduce((n, x) => n + x.v, 0);
  // The price itself uses the first colour in Area and Line, so EMA 9 only joins the candles.
  const emas = round || !show.ema ? [] : [[9, 0], [21, 1], [50, 2]].slice(type === 'candle' ? 0 : 1);
  return (
    <Card title="Live BTC/USD Price Action" className={`price ${big ? 'max' : ''}`} right={<div className="head-tools"><ChartTypeSwitcher value={type} onChange={setType} label="Price" /><Seg value={frame} onChange={setFrame} options={['round', '60', '300', '3600', '86400'].map((k) => [k, FRAMES[k]])} label="Time frame" /><ChartOptions options={OPTIONS} value={show} onChange={setShow} /><ExpandButton big={big} setBig={setBig} label="price chart" /></div>}>
      {b && <div className="legend">
        <p><b>BTC/USD · {FRAMES[frame]} · Coinbase</b><i className={live.price_ok ? 'dot live' : 'dot'} /><span className="mut" title={stream.on ? 'Every Coinbase trade, as it happens' : 'Updates about once a second from the bot'}>{stream.on ? `REAL TIME · $${stream.price.toLocaleString('en-US', { minimumFractionDigits: 2 })}` : live.demo ? 'Demo prices' : 'Updating every second'}</span><span className="amber">O {whole(b.o)}&ensp;H {whole(b.h)}&ensp;L {whole(b.l)}&ensp;C {whole(b.c)}</span><span className={b.c >= f.o ? 'good' : 'bad'}>{signed(b.c - f.o)} ({signed(((b.c - f.o) / f.o) * 100, 2)}% in view)</span></p>
        <p className="mut">{!round && <span>Volume: <span className="good">{b.v.toFixed(2)} BTC</span>, {turnover.toFixed(0)} in view</span>}{emas.map(([n, i]) => <span key={n} className="key" style={{ '--c': T.series[i] }}>EMA {n}</span>)}</p>
      </div>}
      {b ? <Chart bars={bars} bucket={size} mode={type} theme={theme} motion={motion} height={big ? 'fill' : height} tag={theme.vars.accent2} name="Bitcoin" volume={round ? null : show} lines={emas.map(([n, i]) => line(n, i))} markers={show.trades ? markers : []}
        hline={a.line && show.beat ? { y: round ? a.line : a.line - shift, label: `Line to beat (${tf})`, always: round } : null} cone={round && a.exp && a.left > 0 ? { t: bars.at(-1).t + size / 2, y: bars.at(-1).c, left: a.left, move: a.exp } : null}
        domain={round ? [live.start - 60, live.start + live.len] : undefined} xFmt={(t) => (g >= 3600 ? day(t) + (g === 3600 ? ` ${clock(t)}` : '') : clock(t, round))} yFmt={whole} />
        : <p className="mut pad">{error ? `Price history isn't available: ${error.message}` : 'Loading prices…'}</p>}
    </Card>
  );
}
