import { Lock, TriangleAlert } from 'lucide-react';
import { usd } from '../lib/format.js';
import { Card } from './ui.jsx';

function Ring({ part, color, value, sub, label }) {
  const c = 2 * Math.PI * 44;
  return (
    <div className="ring"><div><svg viewBox="0 0 100 100" aria-hidden="true">
      <circle cx="50" cy="50" r="44" stroke="var(--line)" /><circle cx="50" cy="50" r="44" stroke={color} strokeDasharray={`${c * Math.min(1, part)} ${c}`} transform="rotate(-90 50 50)" strokeLinecap={part > 0 ? 'round' : 'butt'} />
    </svg><p><b>{value}</b>{sub && <small style={{ color }}>{sub}</small>}</p></div><span>{label}</span></div>
  );
}

export function RiskCenter({ live }) {
  const g = live.guard, risk = live.open.reduce((s, o) => s + Math.max(0, o.cost + o.fee_in + o.fee_out - o.proceeds), 0);
  const used = Math.max(0, -live.day) + risk, part = Math.min(1, used / g.max_daily_loss_usd);
  return (
    <Card title="Risk Guardrails & Safety Center">
      <div className="risk">
        <Ring part={1} color="var(--accent2)" value={usd(g.max_notional_usd)} sub="ENFORCED" label="Max Notional Cap" />
        <Ring part={live.bot_today / g.max_orders_per_day} color="var(--accent)" value={`${live.bot_today} / ${g.max_orders_per_day}`} label="Bot Orders Today" />
        <div className="meter" title="Money lost today plus everything at stake in open trades">
          {part >= 0.6 && <TriangleAlert size={22} color="var(--accent2)" aria-label="Most of today's limit is used" />}
          <div role="meter" aria-valuenow={used.toFixed(2)} aria-valuemin="0" aria-valuemax={g.max_daily_loss_usd} aria-label="Daily loss guard"><i style={{ transform: `scaleX(${part})` }} /></div>
          <span>Daily Loss Guard</span><small>{usd(used)} of {usd(g.max_daily_loss_usd)} limit</small>
        </div>
      </div>
      <div className="lockout"><Lock size={26} /><div><b>LIVE LOCKOUT: LOCKED (PAPER ONLY)</b><span>Strict paper execution enforced. No live risk.</span></div></div>
    </Card>
  );
}
