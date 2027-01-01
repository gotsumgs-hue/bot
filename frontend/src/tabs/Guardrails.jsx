import { Power } from 'lucide-react';
import { AccountCard } from '../components/AccountCard.jsx';
import { RiskCenter } from '../components/RiskCenter.jsx';
import { Card, Table } from '../components/ui.jsx';
import { usePoll } from '../hooks/usePoll.js';
import { clock, usd } from '../lib/format.js';

export function Guardrails({ live, api, act }) {
  const { data: g } = usePoll(api.guard, 3000), k = live.cfg.killed;
  return (
    <div className="grid2">
      <RiskCenter live={live} />
      <AccountCard api={api} now={live.now} />
      <Card title="Kill Switch"><p>Stops all new trades, cancels waiting orders and sells everything that can still be sold.</p><button className={k ? '' : 'danger'} onClick={() => act(api.kill(!k), k ? 'Kill switch off' : 'Kill switch on')}><Power size={15} /> {k ? 'Turn kill switch off' : 'KILL: stop and sell everything'}</button></Card>
      <Card title="Limits" sub={live.cfg.mode === 'practice' ? 'practice mode, paper only' : 'config/guardrails.json'}>{g && <Table head={['Limit', '>Value']} rows={[['Real-money trading', 'Not built in'], ['Most per trade', usd(g.max_notional_usd)], ['Most lost per day', usd(g.max_daily_loss_usd)], ['Bot orders per day', g.max_orders_per_day], ['Bot wait between orders', `${g.cooldown_minutes} min`]]} />}<p className="mut">Open trades count as if they will lose, so they limit new ones. Switch between Practice and Strict in the Strategies tab. Strict uses config/guardrails.json.</p></Card>
      <Card title="Right Now" sub="logs/guardrail_state.json">{g && <Table head={['State', '>Value']} rows={[['Bot orders today', g.orders], ['At stake in open trades', usd(g.open_risk)], ['Today', usd(g.day_pnl, true)], ['Bot may spend', usd(g.can_spend_usd)], ['Holding it back', g.blocked_reason || 'Nothing'], ...Object.entries(g.last_order_by_symbol).map(([s, t]) => [`Last ${s} order`, `${clock(Date.parse(t) / 1000, true)} ET`])]} />}</Card>
    </div>
  );
}
