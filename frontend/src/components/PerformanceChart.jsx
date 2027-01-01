import { usePoll } from '../hooks/usePoll.js';
import { clock, day, signed } from '../lib/format.js';
import { Chart } from './Chart.jsx';
import { ChartTypeSwitcher, useChartType } from './ChartTypeSwitcher.jsx';
import { Card } from './ui.jsx';

export function PerformanceChart({ live, api, theme, motion, id = 'performance', height = 190 }) {
  const [type, setType] = useChartType(id, 'area');
  const { data } = usePoll(api.performance, 10000, [live.closes[0]?.id]);
  const T = theme.chart, d = data || { all: [], bot: [], signals: [] };
  const first = Math.min(...[d.all, d.bot, d.signals].filter((x) => x.length).map((x) => x[0][0]));
  // Steps, not slopes: the balance doesn't change between trades.
  const step = (p) => { const out = [[first - 60, 0]]; p.forEach(([t, v]) => { out.push([t - 1e-3, out.at(-1)[1]], [t, v]); }); out.push([live.now, out.at(-1)[1]]); return out; };
  const any = isFinite(first), span = live.now - first + 60;
  return (
    <Card title="Strategy Performance" sub="% of starting balance" right={<ChartTypeSwitcher value={type} onChange={setType} label="Performance" />}>
      <p className="ohlc"><span className="key" style={{ '--c': T.series[0] }}>All trades</span><span className="key" style={{ '--c': T.series[1] }}>Bot only</span><span className="key" style={{ '--c': T.series[2] }} title="A benchmark: what $1 on the bot's pick every round would have made, ignoring its own rules">$1 on every signal, no rules</span></p>
      {any ? <Chart points={step(d.all)} bucket={Math.max(60, Math.ceil(span / 40))} mode={type} theme={theme} motion={motion} height={height} name="All trades" hline={{ y: 0, always: true }}
        lines={[{ name: 'Bot only', color: T.series[1], points: step(d.bot) }, { name: 'Every signal', color: T.series[2], points: step(d.signals), thin: true }]}
        xFmt={(t) => (span > 86400 ? `${day(t)} ${clock(t)}` : clock(t))} yFmt={(v) => `${signed(v, 1)}%`} />
        : <p className="mut pad">Starts once the first round has been scored, about 6 minutes after the bot starts.</p>}
    </Card>
  );
}
