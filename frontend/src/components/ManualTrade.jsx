import { X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { cents, mmss, usd } from '../lib/format.js';
import { ROUNDS } from '../lib/markets.js';
import { ExitsForm } from './ExitsForm.jsx';
import { feeOf, OpenTrades, OrderBook } from './Round.jsx';
import { Seg, Stats } from './ui.jsx';

const DONE = { SUBMITTED_PAPER: 'Paper trade filled', DRY_RUN_APPROVED: 'Dry run: checked and logged, not filled', ACCEPTED_LIMIT: 'Limit order placed' };

// The same choices as Polymarket's order ticket: Buy/Sell, Market/Limit, Up/Down, amount.
export function ManualTrade({ live, tf, setTf, first, act, api, onClose }) {
  const ref = useRef(null), a = live.a || {};
  const [tab, setTab] = useState('buy'), [side, setSide] = useState(first || 'up'), [mode, setMode] = useState('market');
  const [stake, setStake] = useState(2), [limit, setLimit] = useState(50), [shares, setShares] = useState(5), [part, setPart] = useState(1);
  useEffect(() => { ref.current.showModal(); }, []);
  const buying = tab === 'buy', isLimit = buying && mode === 'limit', p = isLimit ? limit / 100 : a[side], name = side === 'up' ? 'Up' : 'Down';
  const cost = isLimit ? shares * (p + feeOf(live, p)) : stake, allowed = Math.min(cost, live.room), qty = p ? allowed / (p + feeOf(live, p)) : 0;
  const held = live.open.filter((o) => o.tf === tf && o.side === side && !o.waiting), heldQty = held.reduce((s, o) => s + o.rem, 0), bid = a[`${side}_bid`];
  const buy = () => act(api.submit({ tf, side, usd: cost, ...(isLimit ? { limit: p } : { expect: p }) }).then((r) => {
    if (!DONE[r.status]) throw new Error((r.reasons || [r.status]).join('. '));
    return DONE[r.status];
  }));
  const sell = () => act((async () => { for (const o of held) await api.sell(o.id, part); return `Sold ${name}`; })());
  return (
    <dialog ref={ref} onClose={onClose} onClick={(e) => e.target === ref.current && ref.current.close()} aria-label="Manual trade override">
      <div className="card-head"><h2>Manual Trade Override<small>paper money, closes in {mmss(a.left)}</small></h2><button onClick={() => ref.current.close()} aria-label="Close"><X size={16} /></button></div>
      <div className="manual"><div>
        <div className="row"><Seg value={tf} onChange={setTf} options={ROUNDS.map(([k, n]) => [k, n])} label="Round" /></div>
        <div className="row split"><Seg value={tab} onChange={setTab} options={[['buy', 'Buy'], ['sell', 'Sell']]} label="Buy or sell" />{buying && <Seg value={mode} onChange={setMode} options={[['market', 'Market'], ['limit', 'Limit']]} label="Order type" />}</div>
        <div className="buys">{['up', 'down'].map((d) => <button key={d} className={d} aria-pressed={side === d} onClick={() => setSide(d)}>{d === 'up' ? 'Up' : 'Down'} <b>{cents(buying ? a[d] : a[`${d}_bid`])}</b></button>)}</div>
        {buying && !isLimit && <><label className="field">Amount <span>$ <input type="number" min="1" value={stake || ''} onChange={(e) => setStake(+e.target.value)} /></span></label>
          <div className="row">{[1, 5, 10].map((n) => <button key={n} onClick={() => setStake(stake + n)}>+${n}</button>)}<button onClick={() => setStake(Math.floor(live.room * 100) / 100)}>Max</button><button onClick={() => setStake(0)}>Clear</button></div></>}
        {isLimit && <><label className="field">Limit price <span><input type="number" min="1" max="99" value={limit || ''} onChange={(e) => setLimit(+e.target.value)} /> c</span></label>
          <label className="field">Shares <span><input type="number" min="1" value={shares || ''} onChange={(e) => setShares(+e.target.value)} /></span></label><p className="mut">Fills when sellers reach your price. Cancelled when the round ends.</p></>}
        {!buying && (heldQty ? <div className="row"><span>You hold {heldQty.toFixed(1)} {name}</span><Seg value={part} onChange={setPart} options={[[0.25, '25%'], [0.5, '50%'], [1, 'Max']]} label="How much to sell" /></div> : <p className="mut">You hold no {name} shares in this round.</p>)}
        {buying ? <Stats items={[['Price', cents(p)], ['Shares', qty ? qty.toFixed(1) : '–'], ['Total with fee', usd(allowed)], ['To win', qty ? usd(qty) : '–', 'good']]} /> : heldQty > 0 && <Stats items={[['Price', cents(bid)], ['You receive', bid ? `about ${usd(heldQty * part * (bid - feeOf(live, bid)))}` : '–']]} />}
        <button className={`go ${side}`} disabled={buying ? !p || !!live.room_why || !(cost >= 1) : !heldQty || !bid} onClick={buying ? buy : sell}>{buying ? 'Buy' : 'Sell'} {name}</button>
        {buying && <p className={live.room_why ? 'bad' : 'mut'}>{live.room_why || `Limits allow up to ${usd(live.room)} right now. Larger amounts are cut to fit.`}{live.cfg.dry_run && ' Dry run is on, so nothing will fill.'}</p>}
        {live.cfg.auto_exit.on && <p className="mut">Every trade gets a trailing stop {live.cfg.auto_exit.trail}c below its best price, and a take profit.</p>}
        <details><summary>Extra exits for manual trades</summary><ExitsForm value={live.cfg.my_exits} onSave={(v) => act(api.settings({ my_exits: v }), 'Saved')} /></details>
      </div><div><h3>Order book</h3><OrderBook live={live} /></div></div>
      <OpenTrades live={live} act={act} api={api} />
    </dialog>
  );
}
