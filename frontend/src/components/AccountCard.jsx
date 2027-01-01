import { usePoll } from '../hooks/usePoll.js';
import { ago, usd } from '../lib/format.js';
import { Card, Stats, Table } from './ui.jsx';

export function AccountCard({ api, now }) {
  const { data: a } = usePoll(api.account, 5000);
  if (!a) return null;
  const known = a.at != null;
  return (
    <Card title="Polymarket US Account" sub="read-only">
      {a.state === 'demo' && <p className="mut">Not used in the demo.</p>}
      {a.state === 'none' && <><p>Not connected. To show your real balance here:</p><ol className="lessons">
        <li>Create a key at <a href="https://polymarket.us/developer" target="_blank" rel="noreferrer">polymarket.us/developer</a>. Sign in the same way as in the app.</li>
        <li>Double-click <b>connect-polymarket.bat</b> in the bot's folder and paste the key there.</li></ol></>}
      {a.state === 'error' && <p className="bad">{a.message}.</p>}
      {known && <><Stats big items={[['Balance', usd(a.cash)], ['Buying power', usd(a.buying_power)], ['Open positions', a.positions.length + (a.more ? '+' : '')]]} />
        {a.positions.length > 0 && <Table head={['Position', '>Shares', '>Cost', '>Value']} rows={a.positions.map((p) => ({ key: p.slug, cells: [`${p.title}${p.outcome ? `: ${p.outcome}` : ''}`, p.qty, usd(p.cost), usd(p.value)] }))} />}
        <p className="mut">Updated {ago(now - a.at)}. This is real money, and the bot doesn't trade with it.</p></>}
      <p className="mut">The bot only reads this account. It has no code to place real orders. Your key stays on this computer.</p>
    </Card>
  );
}
