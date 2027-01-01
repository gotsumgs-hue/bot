import { X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { cents, mmss, sideName } from '../lib/format.js';
import { ExitsForm } from './ExitsForm.jsx';
import { feeOf, OpenTrades, OrderBook } from './Round.jsx';
import { Seg } from './ui.jsx';

const DONE = { SUBMITTED_PAPER: 'Paper trade filled', DRY_RUN_APPROVED: 'Dry run: checked and logged, not filled', ACCEPTED_LIMIT: 'Limit order placed' };

export function ManualTrade({ live, tf, setTf, act, api, onClose }) {
  const ref = useRef(null), [stake, setStake] = useState(2), [mode, setMode] = useState('market'), [limit, setLimit] = useState(60), a = live.a || {};
  useEffect(() => { ref.current.showModal(); }, []);
  const send = (side) => act(api.submit({ tf, side, usd: stake, ...(mode === 'limit' ? { limit: limit / 100 } : { expect: a[side] }) }).then((r) => {
    if (!DONE[r.status]) throw new Error((r.reasons || [r.status]).join('. '));
    return DONE[r.status];
  }));
  return (
    <dialog ref={ref} onClose={onClose} onClick={(e) => e.target === ref.current && ref.current.close()} aria-label="Manual trade override">
      <div className="card-head"><h2>Manual Trade Override<small>paper money, closes in {mmss(a.left)}</small></h2><button onClick={() => ref.current.close()} aria-label="Close"><X size={16} /></button></div>
      <div className="manual"><div>
        <div className="row"><Seg value={tf} onChange={setTf} options={[['5m', 'BTC 5m'], ['15m', 'BTC 15m']]} label="Round" /><Seg value={mode} onChange={setMode} options={[['market', 'Market'], ['limit', 'Limit']]} label="Order type" /></div>
        <div className="row"><Seg value={stake} onChange={setStake} options={[1, 2, 3, 5, 10, 25].map((x) => [x, `$${x}`])} label="Amount" /><label>$ <input type="number" min="1" value={stake || ''} onChange={(e) => setStake(+e.target.value)} aria-label="Dollars" /></label></div>
        {mode === 'limit' && <label className="field">Your price, in cents <input type="number" min="1" max="99" value={limit || ''} onChange={(e) => setLimit(+e.target.value)} /></label>}
        <div className="buys">{['up', 'down'].map((d) => {
          const p = mode === 'limit' ? limit / 100 : a[d], q = p ? Math.min(stake, live.room) / (p + feeOf(live, p)) : 0;
          return <button key={d} className={d} disabled={!p || !!live.room_why || stake < 1} onClick={() => send(d)}>{sideName(d)}<b>{cents(p)}</b>{q > 0 ? `${q.toFixed(1)} shares, win +$${(q * (1 - p - feeOf(live, p))).toFixed(2)}` : ' '}</button>;
        })}</div>
        <p className={live.room_why ? 'bad' : 'mut'}>{live.room_why || `Guardrails allow up to $${live.room.toFixed(2)} right now. Larger amounts are cut to fit.`}{live.cfg.dry_run && ' Dry run is on, so nothing will fill.'}</p>
        <h3>Exits for your manual trades</h3><ExitsForm value={live.cfg.my_exits} onSave={(v) => act(api.settings({ my_exits: v }), 'Saved')} />
      </div><div><h3>Order book</h3><OrderBook live={live} /></div></div>
      <OpenTrades live={live} act={act} api={api} />
    </dialog>
  );
}
