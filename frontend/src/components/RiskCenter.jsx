import { Lock, TriangleAlert } from 'lucide-react';
import { usd } from '../lib/format.js';
import { Card } from './ui.jsx';

function Ring({ part, color, to, id, glow, value, sub, label }) {
  const c = 2 * Math.PI * 44;
  return (
    <div className={`ring ${glow ? 'glow' : ''}`} style={{ '--c': color }}><div><svg viewBox="0 0 100 100" aria-hidden="true">
      <defs><linearGradient id={id} x1="0" y1="0" x2="1" y2="1"><stop stopColor={to || color} /><stop offset="1" stopColor={color} /></linearGradient></defs>
      <circle cx="50" cy="50" r="44" stroke="var(--line)" /><circle cx="50" cy="50" r="44" stroke={`url(#${id})`} strokeDasharray={`${c * Math.min(1, part)} ${c}`} transform="rotate(-90 50 50)" strokeLinecap={part > 0 ? 'round' : 'butt'} />
    </svg><p><b>{value}</b>{sub && <small style={{ color }}>{sub}</small>}</p></div><span>{label}</span></div>
  );
}

export function RiskCenter({ live }) {
  const g = live.guard, risk = live.open.reduce((s, o) => s + Math.max(0, o.cost + o.fee_in + o.fee_out - o.proceeds), 0);
  const used = Math.max(0, -live.day) + risk, part = Math.min(1, used / g.max_daily_loss_usd);
  return (
    <Card title="Risk Guardrails & Safety Center" className="risk-card">
      <div className="risk">
        <Ring id="ring-cap" glow part={1} color="var(--accent2)" value={usd(g.max_notional_usd)} sub="ENFORCED" label="Max Notional Cap" />
        <Ring id="ring-orders" to="var(--accent2b)" part={live.bot_today / g.max_orders_per_day} color="var(--accent)" value={`${live.bot_today} / ${g.max_orders_per_day}`} label="Bot Orders Today" />
        <div className="meter" title="Money lost today plus everything at stake in open trades">
          <TriangleAlert size={26} className={part >= 0.6 ? 'bad' : 'amber'} aria-hidden="true" />
          <div role="meter" aria-valuenow={used.toFixed(2)} aria-valuemin="0" aria-valuemax={g.max_daily_loss_usd} aria-label="Daily loss guard"><i style={{ transform: `scaleX(${part})` }} /><u style={{ left: `${part * 100}%` }} /></div>
          <span>Daily Loss Guard</span><small>{usd(used)} of {usd(g.max_daily_loss_usd)} limit</small>
        </div>
      </div>
      <div className="lockout"><Lock size={28} fill="currentColor" fillOpacity=".35" /><div><b>LIVE LOCKOUT: LOCKED (PAPER ONLY)</b><span>Strict paper execution enforced. No live risk.</span></div></div>
    </Card>
  );
}
