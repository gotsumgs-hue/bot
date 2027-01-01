import { ChevronLeft, ChevronRight } from 'lucide-react';
import { useState } from 'react';
import { TradeTable } from '../components/TradeTable.jsx';
import { Card, Stats } from '../components/ui.jsx';
import { usePoll } from '../hooks/usePoll.js';
import { tone, usd } from '../lib/format.js';

export function CalendarTab({ api, live }) {
  const { data: d } = usePoll(api.calendar, 15000, [live.closes[0]?.id]);
  const { data: trades } = usePoll(api.trades, 15000, [live.closes[0]?.id]);
  const [pick, setMonth] = useState(null), [sel, setSel] = useState(null);
  if (!d) return <p className="mut pad">Loading…</p>;
  const month = pick || d.today.slice(0, 7), [y, m] = month.split('-').map(Number), n = new Date(y, m, 0).getDate();
  const move = (k) => { const x = new Date(y, m - 1 + k, 1); setMonth(`${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, '0')}`); setSel(null); };
  const keys = Array.from({ length: n }, (_, i) => `${month}-${String(i + 1).padStart(2, '0')}`), has = keys.map((k) => d.days[k]).filter(Boolean), total = has.reduce((s, x) => s + x.pnl, 0);
  return (
    <div className="col">
      <Card title={<span className="month"><button onClick={() => move(-1)} aria-label="Previous month"><ChevronLeft size={16} /></button>{new Date(y, m - 1, 1).toLocaleString('en-US', { month: 'long', year: 'numeric' })}<button onClick={() => move(1)} aria-label="Next month"><ChevronRight size={16} /></button></span>}
        right={<Stats items={[['Month P&L', usd(total, true), tone(total)], ['Winning days', has.filter((x) => x.pnl > 0).length], ['Losing days', has.filter((x) => x.pnl <= 0).length], ['Trades', has.reduce((s, x) => s + x.n, 0)]]} />}>
        <div className="cal">{['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].map((x) => <div key={x} className="hd">{x}</div>)}
          {Array.from({ length: new Date(y, m - 1, 1).getDay() }, (_, i) => <span key={i} />)}
          {keys.map((k, i) => { const x = d.days[k], t = k === d.today ? 'today' : ''; return x ? <button key={k} className={`${x.pnl > 0 ? 'w' : 'l'} ${t}`} aria-pressed={sel === k} onClick={() => setSel(k)}>{i + 1}<b>{usd(x.pnl, true)}</b><small>{x.wins} of {x.n} won</small></button> : <div key={k} className={`mut ${t}`}>{i + 1}</div>; })}</div>
      </Card>
      <Card title={sel || 'Day details'}>{sel ? <TradeTable trades={(trades || []).filter((t) => t.day === sel)} /> : <p className="mut">Pick a day to see its trades. Days run midnight to midnight Eastern. Results are also saved to logs/daily_calendar.json at 11:55 PM.</p>}</Card>
    </div>
  );
}
