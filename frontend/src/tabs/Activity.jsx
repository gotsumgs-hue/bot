import { useState } from 'react';
import { AuditRow, KINDS } from '../components/AuditLog.jsx';
import { TradeTable } from '../components/TradeTable.jsx';
import { Card, Seg } from '../components/ui.jsx';
import { usePoll } from '../hooks/usePoll.js';

const LABEL = { '': 'Everything', buy: 'Buys', sell: 'Sells', win: 'Wins', loss: 'Losses', dry: 'Dry runs', blocked: 'Blocked', skip: 'Skipped rounds', order: 'Limit orders', learn: 'Learning', error: 'Problems', system: 'System', calendar: 'Calendar' };

export function Activity({ api, live }) {
  const [kind, setKind] = useState('');
  const { data } = usePoll(() => api.activity(kind), 5000, [kind]);
  const { data: trades } = usePoll(api.trades, 10000, [live.closes[0]?.id]);
  return (
    <div className="col">
      <Card title="Trade Journal" right={<a href="/api/trades.csv">Download CSV</a>}><TradeTable trades={trades || []} /></Card>
      <Card title="Full Audit Trail" sub="also saved in logs/paper_order_audit.jsonl"><Seg value={kind} onChange={setKind} options={Object.keys(LABEL).map((k) => [k, LABEL[k]])} label="Filter" />
        <ul className="feed tall">{(data || []).map((e) => <AuditRow key={e.id} e={e} now={live.now} />)}{data && !data.length && <li className="mut">Nothing here yet.</li>}</ul></Card>
    </div>
  );
}
