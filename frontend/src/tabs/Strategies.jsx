import { AutoExits } from '../components/AutoExits.jsx';
import { ExitsForm } from '../components/ExitsForm.jsx';
import { PerformanceChart } from '../components/PerformanceChart.jsx';
import { SettingField } from '../components/SettingField.jsx';
import { Card, Num, Seg, Stats, Table, Toggle } from '../components/ui.jsx';
import { usePoll } from '../hooks/usePoll.js';
import { pct, usd } from '../lib/format.js';

export function Strategies(p) {
  const { live, api, act } = p, c = live.cfg, r100 = (v) => +(v * 100).toFixed(1);
  const { data: d } = usePoll(api.learning, 15000, [live.closes[0]?.id]);
  const { data: ready } = usePoll(api.ready, 15000, [live.closes[0]?.id]);
  const save = (k, div = 1) => (v) => act(api.settings({ [k]: v / div }), 'Saved');
  const win = (k, i) => (v) => act(api.settings({ [k]: c[k].map((x, j) => (j === i ? v : x)) }), 'Saved');
  const group = (g) => <Table head={['', '>Trades', '>Win rate', '>Needed', '>P&L']} rows={(g || []).map((x) => { const be = x.avg_entry + live.fee * x.avg_entry * (1 - x.avg_entry); return [x.name, x.n, pct(x.win_rate), `about ${pct(be)}`, <Num v={x.pnl}>{usd(x.pnl, true)}</Num>]; })} />;
  return (
    <div className="col">
      <PerformanceChart {...p} id="strategy" height={230} />
      <div className="grid2">
        {ready && <Card title={ready.ready ? 'Go-live Check: every check passed' : 'Go-live Check: not ready for real money'}>
          <ul className="checks">{ready.items.map(([n, ok, t]) => <li key={n}><span className={ok ? 'good' : 'bad'}>{ok ? '✓' : '✕'}</span>{n}<em>{t}</em></li>)}</ul>
          <p className="mut">80% wins isn't enough on its own: paying 85c a share, winning 80% of the time loses money. Only the bot's own trades count here.</p></Card>}
        <Card title="Record So Far"><Stats big items={[['Bot win rate', live.sum_bot.n ? pct(live.sum_bot.win_rate, 1) : '–'], ['Bot trades', live.sum_bot.n], ['Bot P&L', usd(live.sum_bot.pnl, true)], ['All trades P&L', usd(live.sum.pnl, true)], ['Fees paid', usd(live.sum.fees)], ['Cash', usd(live.cash)]]} /></Card>
        <AutoExits live={live} act={act} api={api} />
        <Card title="When the bot may trade" right={<Seg value={c.mode} onChange={(m) => act(api.settings({ mode: m }), m === 'practice' ? 'Practice mode on' : 'Strict mode on')} options={[['practice', 'Practice'], ['strict', 'Strict']]} label="Mode" />}>
          <p className="mut">{c.mode === 'practice' ? 'Practice: only trades with a high win chance, where fees are lowest, and room for several at once.' : "Strict: your guide's full checklist and the original limits."} Switching resets the numbers below.</p>
          <SettingField label="Lowest win chance" value={r100(c.min_prob)} unit="%" onSave={save('min_prob', 100)} /><SettingField label="Smallest edge after fees" value={r100(c.min_edge)} step=".5" unit="c" onSave={save('min_edge', 100)} />
          <SettingField label="Smallest Z distance from the line" value={c.min_z} step=".1" onSave={save('min_z')} /><SettingField label="Widest spread" value={r100(c.max_spread)} unit="c" onSave={save('max_spread', 100)} /><SettingField label="Most line crosses" value={c.max_crosses} onSave={save('max_crosses')} />
          {[['win_5m', '5-minute'], ['win_15m', '15-minute'], ['win_1h', '1-hour']].map(([k, n]) => ['ends', 'starts'].map((w, i) => <SettingField key={k + i} label={`${n} entry window ${w} at`} value={c[k][i]} unit="s left" onSave={win(k, i)} />))}
          <Toggle on={c.streak.on} onChange={(v) => act(api.settings({ streak: { on: v } }), 'Saved')}>Take a break after a losing streak</Toggle>
          <SettingField label="Losses in a row before a break" value={c.streak.losses} onSave={(v) => act(api.settings({ streak: { losses: v } }), 'Saved')} /><SettingField label="Length of the break" value={c.streak.hours} step=".5" unit="hours" onSave={(v) => act(api.settings({ streak: { hours: v } }), 'Saved')} />
          <Toggle on={!!c.moon_filter} onChange={(v) => act(api.settings({ moon_filter: v }), v ? 'Moon filter on' : 'Moon filter off')}>Skip trades the Moon rules disagree with</Toggle>
          <p className="mut">The Moon rules come from the video you added. They showed no reliable edge in the backtest, so this starts off.</p>
          <p className="mut">Changing rules after seeing results makes the record less trustworthy. Every change is logged.</p></Card>
        <Card title="Extra exits for the bot's trades"><ExitsForm value={c.bot_exits} onSave={(v) => act(api.settings({ bot_exits: v }), 'Saved')} /><p className="mut">Added on top of the automatic ones.</p></Card>
        <Card title="Bot trades by rules" sub="did the change help?">{group(d?.by_rules)}</Card><Card title="Bot trades by round length">{group(d?.by_tf)}</Card><Card title="Bot trades by side">{group(d?.by_side)}</Card><Card title="All trades by how they ended">{group(d?.by_exit)}</Card>
      </div>
    </div>
  );
}
