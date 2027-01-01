import { CalendarDays, CircleCheck, CircleX, FlaskConical, Info, Lightbulb, Lock, Search, ShoppingCart, SkipForward, Trash2, TrendingUp, TriangleAlert } from 'lucide-react';
import { useState } from 'react';
import { useLocal } from '../hooks/useLocal.js';
import { ago, clock } from '../lib/format.js';
import { Card } from './ui.jsx';

export const KINDS = {
  buy: ['SUBMITTED_PAPER', TrendingUp, 'accent'], sell: ['SOLD_PAPER', ShoppingCart, 'accent'], dry: ['DRY_RUN_APPROVED', FlaskConical, 'amber'], blocked: ['BLOCKED_GUARDRAIL', Lock, 'bad'],
  win: ['TRADE_CLOSED: WIN', CircleCheck, 'good'], loss: ['TRADE_CLOSED: LOSS', CircleX, 'bad'], skip: ['ROUND_SKIPPED', SkipForward, 'amber'], order: ['LIMIT_ORDER', ShoppingCart, 'accent'],
  learn: ['MODEL_UPDATE', Lightbulb, 'good'], error: ['PROBLEM', TriangleAlert, 'bad'], system: ['SYSTEM', Info, 'accent'], calendar: ['DAILY_CALENDAR_SAVED', CalendarDays, 'accent'],
};

export function AuditRow({ e, now }) {
  const [name, Icon, tone] = KINDS[e.kind] || KINDS.system;
  return <li><Icon size={19} className={tone} /><div><b>{name}{e.tf ? ` BTC ${e.tf}` : ''}</b><span>{e.msg}</span></div><time title={`${clock(e.ts, true)} ET`}>{ago(now - e.ts)}</time></li>;
}

export function AuditLog({ live }) {
  const [q, setQ] = useState('');
  const [cleared, setCleared] = useLocal('audit.cleared', 0);
  // A new database (or the demo) restarts its numbering; don't let an old "clear" hide it.
  const top = live.recent[0]?.id ?? 0, from = cleared > top ? 0 : cleared;
  const rows = live.recent.filter((e) => e.id > from && `${(KINDS[e.kind] || [])[0]} ${e.tf || ''} ${e.msg}`.toLowerCase().includes(q.toLowerCase()));
  return (
    <Card title="Audit Log & Telemetry Stream" className="audit">
      <div className="row"><label className="search"><Search size={16} /><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search..." aria-label="Search the audit log" /></label>
        {from ? <button onClick={() => setCleared(0)}>Show all</button> : null}
        <button onClick={() => setCleared(top)} title="Hides these entries here. Nothing is deleted from the log files."><Trash2 size={15} /> Clear</button></div>
      <ul className="feed">{rows.map((e) => <AuditRow key={e.id} e={e} now={live.now} />)}{!rows.length && <li className="mut">{q ? 'No matches.' : 'Nothing new since you cleared this view.'}</li>}</ul>
    </Card>
  );
}
