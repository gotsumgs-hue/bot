import { Chart } from '../components/Chart.jsx';
import { ChartTypeSwitcher, useChartType } from '../components/ChartTypeSwitcher.jsx';
import { Card, Num, Stats, Table } from '../components/ui.jsx';
import { usePoll } from '../hooks/usePoll.js';
import { cents, pct, signed } from '../lib/format.js';

const W = { bias: 'Lean (bias)', fair: 'Distance to line', market: 'Market price', momentum: 'Momentum', flow: 'Buy/sell flow', book: 'Order book lean' };
const f3 = (v) => (v == null ? '–' : v.toFixed(3));

export function Learning({ api, theme, motion }) {
  const { data: d, error } = usePoll(api.learning, 15000);
  const [type, setType] = useChartType('accuracy', 'line');
  if (!d) return <p className="mut pad">{error ? error.message : 'Loading…'}</p>;
  const T = theme.chart, c = d.curve;
  return (
    <div className="col">
      <Card title="Lessons So Far"><ul className="lessons">{d.lessons.map((x) => <li key={x}>{x}</li>)}</ul></Card>
      <div className="grid2">
        <Card title="Is the bot more accurate than the market?" sub="forecast error, lower is better" right={<ChartTypeSwitcher value={type} onChange={setType} label="Accuracy" />}>
          <p className="ohlc"><span className="key" style={{ '--c': T.series[0] }}>Bot</span><span className="key" style={{ '--c': T.series[1] }}>Market price</span></p>
          {c.length > 1 ? <Chart points={c.map((p) => [p[0], p[1]])} bucket={Math.max(2, Math.ceil(c.at(-1)[0] / 40))} mode={type} theme={theme} motion={motion} height={210} name="Bot" lines={[{ name: 'Market', color: T.series[1], points: c.map((p) => [p[0], p[2]]) }]} xFmt={(x) => `Round ${Math.round(x)}`} yFmt={(v) => v.toFixed(3)} /> : <p className="mut pad">Appears after about 11 scored rounds.</p>}
          <Stats items={[['Bot', f3(d.brier.p)], ['Market', f3(d.brier.p_market)], ['Starting model', f3(d.brier.p_start)], ['Learned model', f3(d.brier.p_learn)], ['In use', d.promoted ? 'Learned' : 'Starting']]} />
        </Card>
        <Card title="When it says 80%, does it happen 80% of the time?"><Table head={['Bot said UP', 'It went UP', '>Gap', '>Rounds']} rows={d.calibration.map((x) => [pct(x.said), pct(x.was), `${signed((x.was - x.said) * 100)} pts`, x.n])} /></Card>
        <Card title="What the model has learned to weigh"><Table head={['Signal', '>Started at', '>Now']} rows={Object.keys(W).map((k) => [W[k], d.prior[k].toFixed(2), d.weights[k].toFixed(2)])} /><p className="mut">Learned weights only trade after 100 rounds, and only while they beat the starting ones.</p></Card>
        <Card title="Are the rules helping?" sub="rounds each rule blocked"><Table head={['Rule', '>Rounds', '>Would have won', '>Result per share']} rows={d.audit.map((x) => [x.name, x.n, pct(x.win), <Num v={x.per_share}>{signed(x.per_share * 100, 1)}c</Num>])} /></Card>
        <Card title="By time of day" sub="all rounds"><Table head={['Session', '>Rounds', '>Right side', '>Error', '>Crosses', '>Spread']} rows={d.sessions.map((x) => [x.name, x.n, pct(x.right), f3(x.brier), x.cross.toFixed(1), cents(x.spread, 1)])} /></Card>
        <Card title="Start Call"><Stats big items={[['Right', pct(d.start_call.right, 1)], ['Rounds', d.start_call.n]]} /></Card>
      </div>
    </div>
  );
}
