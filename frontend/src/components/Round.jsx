import { cents, mmss, pct, sideName, signed, tone, usd, whole } from '../lib/format.js';
import { ROUNDS } from '../lib/markets.js';
import { Card, Num, Seg, Stats, Table } from './ui.jsx';

export const feeOf = (live, p) => live.fee * p * (1 - p);

export function RoundCard({ live, tf, setTf }) {
  const a = live.a || {};
  return (
    <Card title="Current Round" right={<Seg value={tf} onChange={setTf} options={ROUNDS.map(([k, n]) => [k, n])} label="Round length" />}>
      <Stats big items={[['Closes in', mmss(a.left)], ['Line to beat', whole(a.line)], ['Vs line', a.line ? signed(a.spot - a.line) : '–', a.line ? tone(a.spot - a.line) : ''], ['Up costs', cents(a.up)], ['Down costs', cents(a.down)], ["Bot's chance of up", pct(a.p)]]} />
      <Stats items={[['Start Call', live.call ? `${sideName(live.call.side)} ${pct(live.call.p)}` : '–', '', 'First lean of the round. Not a trade signal.'], ['Edge up', cents(a.edge_up, 1), tone(a.edge_up), 'After fees'], ['Edge down', cents(a.edge_down, 1), tone(a.edge_down), 'After fees'], ['Z vs line', signed(a.z, 2)],
        ['Expected move', a.exp ? `±$${a.exp.toFixed(0)}` : '–'], ['Momentum 30s / 60s', `${signed(a.mom30)} / ${signed(a.mom60)}`], ['Buy/sell flow', signed(a.flow, 2)], ['Book lean 1 / 5', `${signed(a.imb1, 2)} / ${signed(a.imb5, 2)}`], ['Line crosses', a.cross ?? '–'],
        ['RSI 14', live.ctx.rsi?.toFixed(0) ?? '–'], ['VWAP 1h', whole(live.ctx.vwap)], ['Support / resistance', `${whole(live.ctx.sup)} / ${whole(live.ctx.res)}`]]} />
    </Card>
  );
}

// Only missing or wrong data is a fault. Everything else just means no good trade right now.
const FAULTS = ['Live data'];

export function Checklist({ live }) {
  const no = live.gates.filter((g) => !g[1]), fault = no.find(([n]) => FAULTS.includes(n));
  const [tone, text] = !live.gates.length ? ['mut', ''] : fault ? ['bad', `Problem: ${fault[2]}. The bot won't trade until this clears.`]
    : !no.length ? ['good', 'Everything passes.'] : ['mut', `Working normally. Waiting on ${no.length} of ${live.gates.length} before it trades.`];
  return (
    <Card title="Bot's Checklist" sub={`${live.cfg.mode === 'practice' ? 'Practice' : 'Strict'} rules, all must pass`}>
      <p className={tone}>{text}</p>
      <ul className="checks">{live.gates.map(([n, ok, t]) => <li key={n}><span className={ok ? 'good' : FAULTS.includes(n) ? 'bad' : 'mut'} aria-label={ok ? 'pass' : FAULTS.includes(n) ? 'problem' : 'waiting'}>{ok ? '✓' : FAULTS.includes(n) ? '✕' : '○'}</span>{n}<em>{t}</em></li>)}{!live.gates.length && <li className="mut">Loading market…</li>}</ul>
    </Card>
  );
}

export function OpenTrades({ live, act, api }) {
  return (
    <Card title="Open Trades">
      <Table head={['Trade', '>Shares', '>In', '>Now', '>Stop', '>Target', '>P&L', '']} empty="No open trades." rows={live.open.map((o) => {
        const v = o.bid == null ? null : o.proceeds + o.rem * (o.bid - feeOf(live, o.bid)) - o.cost - o.fee_in - o.fee_out;
        return { key: o.id, cells: [`${o.source === 'bot' ? 'Bot' : 'You'} ${o.tf} ${sideName(o.side)}`, o.rem.toFixed(1), cents(o.entry, 1), cents(o.bid), live.cfg.auto_exit.on ? cents(o.stop_px) : 'off', live.cfg.auto_exit.on ? cents(o.take_px) : 'off', <Num v={v}>{usd(v, true)}</Num>,
          o.waiting ? <span className="mut">Waiting for result</span> : <span className="nowrap"><button onClick={() => act(api.sell(o.id), 'Sold')}>Sell</button> <button onClick={() => act(api.sell(o.id, 0.5), 'Sold half')}>Half</button></span>] };
      })} />
      {live.orders.length > 0 && <Table head={['Waiting order', '>Price', '>Size', '']} rows={live.orders.map((o) => ({ key: o.id, cells: [`${o.tf} ${sideName(o.side)}`, cents(o.price), usd(o.usd), <button onClick={() => act(api.cancel(o.id), 'Cancelled')}>Cancel</button>] }))} />}
    </Card>
  );
}

export function OrderBook({ live }) {
  if (!live.book) return <p className="mut">No order book yet.</p>;
  return (
    <div className="books">{['up', 'down'].map((d) => {
      const asks = live.book[d].asks.slice(0, 5).reverse(), bids = live.book[d].bids.slice(0, 5), mx = Math.max(1, ...asks.concat(bids).map((z) => z[1]));
      const rows = (r, k) => r.map(([p, q]) => <div key={k + p} className="lvl"><i style={{ transform: `scaleX(${q / mx})`, background: k === 'a' ? 'var(--bear)' : 'var(--bull)' }} /><span>{cents(p)}</span><span>{Math.round(q).toLocaleString()}</span></div>);
      return <div key={d}><b>{sideName(d)}</b><small>Sellers</small>{rows(asks, 'a')}<small>Buyers</small>{rows(bids, 'b')}</div>;
    })}</div>
  );
}
