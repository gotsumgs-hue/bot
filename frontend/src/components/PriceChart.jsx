import { useMemo } from 'react';
import { useCoinbase } from '../hooks/useCoinbase.js';
import { useLocal } from '../hooks/useLocal.js';
import { usePoll } from '../hooks/usePoll.js';
import { cents, clock, day, mmss, sideName, signed, usd, whole } from '../lib/format.js';
import { ROUNDS, VIEWS } from '../lib/markets.js';
import { ema, toCandles } from '../lib/series.js';
import { mergeTicks } from '../lib/ticks.js';
import { Chart } from './Chart.jsx';
import { ChartTypeSwitcher, useChartType } from './ChartTypeSwitcher.jsx';
import { ChartOptions, ExpandButton, useExpanded } from './PanelTools.jsx';
import { Card, Num, Seg } from './ui.jsx';

const OPTIONS = [['ema', 'Moving averages'], ['bars', 'Volume bars'], ['profile', 'Volume by price'], ['trades', 'Trade markers'], ['beat', 'Price to beat']];
const ALL = Object.fromEntries(OPTIONS.map(([k]) => [k, true]));
const BUCKET = { '5m': 5, '15m': 15, '1h': 60 };

/* One market panel. Each panel (id) remembers its own round length, view, type and options. */
export function PriceChart({ id = 'a', start = '5m', api, theme, motion, height = 300, openManual }) {
  const key = id === 'a' ? 'price' : `price.${id}`;
  const [type, setType] = useChartType(key, 'candle');
  const [tf, setTf] = useLocal(`${key}.round`, start), [view, setView] = useLocal(`${key}.view`, '60');
  const [saved, setShow] = useLocal(`${key}.show`, ALL), show = { ...ALL, ...saved }, [big, setBig] = useExpanded();
  const { data: live } = usePoll(() => api.live(tf), 1000, [tf]);
  const V = VIEWS[view] || VIEWS[60], onRound = !V.candles;
  const { data, error } = usePoll(() => (onRound ? Promise.resolve([]) : api.candles(V.candles)), 15000, [view]);
  const stream = useCoinbase(!!live && !live.demo); // every Coinbase trade, as it happens
  const a = live?.a || {}, shift = a.own ? a.line - a.own : 0;
  const spot = stream.price ?? (a.spot == null ? null : a.spot - shift);
  const size = view === 'live' ? 1 : onRound ? BUCKET[tf] : V.candles, from = live && (view === 'live' ? live.now - 45 : live.start - 60);

  const bars = useMemo(() => {
    if (!live) return [];
    if (!onRound) return mergeTicks((data || []).slice(-V.bars).map(([t, o, h, l, c, v]) => ({ t, o, h, l, c, v })), stream.minutes, size, spot, stream.at ?? live.now);
    const px = live.px.filter((p) => p[0] >= from);
    if (view === 'live' && stream.on) px.push(...stream.seconds.filter((p) => p[0] > (px.at(-1)?.[0] ?? from)).map(([t, p]) => [t, p + shift]));
    const out = toCandles(px, size);
    return out.length && spot != null ? mergeTicks(out, stream.minutes, size, spot + shift, Math.max(stream.at ?? 0, live.now)) : out;
  }, [data, live, view, size, spot, shift, stream]);

  const head = (
    <div className="head-tools"><Seg value={tf} onChange={setTf} options={ROUNDS.map(([k, n]) => [k, n])} label="Round length" />
      <select value={view} onChange={(e) => setView(e.target.value)} aria-label="Chart view">
        <optgroup label="Polymarket views">{['live', 'round', '24h'].map((k) => <option key={k} value={k}>{VIEWS[k].name}</option>)}</optgroup>
        <optgroup label="Candle size">{['60', '300', '3600', '86400'].map((k) => <option key={k} value={k}>{VIEWS[k].name}</option>)}</optgroup></select>
      <ChartTypeSwitcher value={type} onChange={setType} label={`Price ${id}`} /><ChartOptions options={OPTIONS} value={show} onChange={setShow} /><ExpandButton big={big} setBig={setBig} label={`chart ${id}`} /></div>
  );
  if (!live) return <Card title="BTC Up or Down" className="price" right={head}><p className="mut pad">Loading…</p></Card>;

  const T = theme.chart, closes = bars.map((b) => b.c), b = bars.at(-1), f = bars[0];
  const line = (n, i) => ({ name: `EMA ${n}`, color: T.series[i], thin: true, points: closes.length > n ? ema(closes, n).map((v, k) => [bars[k].t + size / 2, v]) : [] });
  const markers = live.marks.filter((m) => m.tf === tf).reverse().flatMap((m) => [
    { t: m.ts_open, below: true, color: T.bull, label: ['BUY', `${m.side.toUpperCase()} ${usd(m.cost)}`] },
    ...(m.ts_close ? [{ t: m.ts_close, color: m.pnl > 0 ? T.bull : T.bear, label: [m.pnl > 0 ? 'WIN' : 'LOSS', usd(m.pnl, true)] }] : []),
  ]).sort((x, y) => x.t - y.t);
  // The price itself uses the first colour in Area and Line, so EMA 9 only joins the candles.
  const emas = onRound || !show.ema ? [] : [[9, 0], [21, 1], [50, 2]].slice(type === 'candle' ? 0 : 1);
  const mine = live.open.filter((o) => o.tf === tf), now = (spot ?? a.spot) + shift;
  return (
    <Card title={`BTC Up or Down ${ROUNDS.find(([k]) => k === tf)[2]}`} className={`price ${big ? 'max' : ''}`} right={head}>
      <div className="quote">
        <dl><div><dt>Price to beat</dt><dd>{a.line ? `$${a.line.toLocaleString('en-US', { maximumFractionDigits: 2 })}` : '–'}</dd></div>
          <div><dt>Now <span title={stream.on ? 'Every Coinbase trade, as it happens' : 'Once a second, from the bot'}>{stream.on ? '(Coinbase, real time)' : live.demo ? '(demo)' : '(every second)'}</span></dt><dd className={a.line ? (now >= a.line ? 'good' : 'bad') : ''}>{spot == null ? '–' : `$${now.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`}{a.line ? <small> {now >= a.line ? '▲' : '▼'} ${Math.abs(now - a.line).toFixed(0)}</small> : null}</dd></div>
          <div><dt>Closes in</dt><dd>{mmss(a.left)}</dd></div></dl>
        <div className="updown">{['up', 'down'].map((s) => <button key={s} className={s} disabled={!a[s]} onClick={() => openManual({ tf, side: s })}>{s === 'up' ? 'Up' : 'Down'} <b>{cents(a[s])}</b></button>)}</div>
      </div>
      {mine.map((o) => <p key={o.id} className="holding"><b>{o.source === 'bot' ? 'Bot' : 'You'} {sideName(o.side)}</b> in {cents(o.entry)}, now {cents(o.bid)} <Num v={o.bid - o.entry}>{o.bid == null ? '' : `${signed((o.bid - o.entry) * 100)}c`}</Num>
        {live.cfg.auto_exit.on && <><span className="bad">Stop {cents(o.stop_px)}</span><span className="good">Target {cents(o.take_px)}</span></>}</p>)}
      {b && !onRound && <p className="ohlc extra"><span className="amber">O {whole(b.o)}&ensp;H {whole(b.h)}&ensp;L {whole(b.l)}&ensp;C {whole(b.c)}</span><span className={b.c >= f.o ? 'good' : 'bad'}>{signed(((b.c - f.o) / f.o) * 100, 2)}% in view</span><span>Vol {b.v.toFixed(2)} BTC</span>{emas.map(([n, i]) => <span key={n} className="key" style={{ '--c': T.series[i] }}>EMA {n}</span>)}</p>}
      {b ? <Chart bars={bars} bucket={size} mode={type} theme={theme} motion={motion} height={big ? 'fill' : height} tag={theme.vars.accent2} name="Bitcoin" volume={onRound ? null : show} lines={emas.map(([n, i]) => line(n, i))} markers={show.trades ? markers : []}
        hline={a.line && show.beat ? { y: onRound ? a.line : a.line - shift, label: 'Price to beat', always: view === 'round' } : null} cone={view === 'round' && a.exp && a.left > 0 ? { t: b.t + size / 2, y: b.c, left: a.left, move: a.exp } : null}
        domain={view === 'round' ? [from, live.start + live.len] : undefined} xFmt={(t) => (V.candles >= 3600 ? day(t) + (V.candles === 3600 ? ` ${clock(t)}` : '') : clock(t, onRound && tf !== '1h'))} yFmt={whole} />
        : <p className="mut pad">{error ? `Price history isn't available: ${error.message}` : 'Loading prices…'}</p>}
    </Card>
  );
}
