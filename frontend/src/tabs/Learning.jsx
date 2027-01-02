import { Chart } from '../components/Chart.jsx';
import { ChartTypeSwitcher, useChartType } from '../components/ChartTypeSwitcher.jsx';
import { Card, Num, Stats, Table } from '../components/ui.jsx';
import { usePoll } from '../hooks/usePoll.js';
import { cents, pct, signed, usd } from '../lib/format.js';

const W = { bias: 'Lean (bias)', fair: 'Distance to line', market: 'Market price', momentum: 'Momentum', flow: 'Buy/sell flow', book: 'Order book lean' };
const f3 = (v) => (v == null ? '–' : v.toFixed(3));

// Every lesson in the trading guide, and what the bot does with it.
const PLAYBOOK = [
  ['Pages 4, 20', 'Skip if any check fails, or prices are stale', 'Decides'], ['Page 7', 'Judge distance from the line by time left and volatility (Z, 60-second average)', 'Decides'],
  ['Pages 6, 22', 'Momentum over 30 and 60 seconds must agree', 'Decides'], ['Pages 12, 22', 'Spread of 2c or less; pay the real sellers\' price', 'Decides'],
  ['Pages 13, 22', 'Edge of 5c or more after fees', 'Decides'], ['Page 15', 'Stay out of chop (line crosses)', 'Decides'],
  ['Page 22', 'Enter with 60-120 seconds left in a 5-minute round', 'Decides'], ['Pages 12, 18', 'Don\'t trade against real buying or selling', 'Decides'],
  ['Page 21', 'Loss limit, no chasing, no automatic flipping', 'Decides'],
  ['Page 8', '15-minute trend: higher highs and lows, or lower', 'Testing'], ['Page 9', '9 EMA vs 21 EMA, VWAP, and volume above average', 'Testing'],
  ['Page 14', 'Sweeps and fakeouts', 'Testing'], ['Page 16', '4-7 PM ET fakeouts', 'Testing'], ['Page 22', 'Sell at +10c or -7c instead of holding', 'Testing'], ['Page 5', 'Start Call', 'Testing'],
  ['Pages 9-11', 'RSI, MACD, Donchian and other oscillators', 'Left out'], ['Page 17', 'Scheduled news', 'Not built'],
];
const TONE = { Decides: 'good', Testing: 'amber' };
const share = (x) => (x.n ? <><Num v={x.per_share}>{signed(x.per_share * 100, 1)}c</Num> <span className="mut">({x.n})</span></> : '–');

export function Learning({ api, theme, motion }) {
  const { data: d, error } = usePoll(api.learning, 15000);
  const [type, setType] = useChartType('accuracy', 'line');
  if (!d) return <p className="mut pad">{error ? error.message : 'Loading…'}</p>;
  const T = theme.chart, c = d.curve;
  return (
    <div className="col">
      <Card title="Lessons So Far"><ul className="lessons">{d.lessons.map((x) => <li key={x}>{x}</li>)}</ul></Card>
      <div className="grid2">
        {d.blind && <Card title="Blind Test on Past Months" sub={`${d.blind.from} to ${d.blind.to}`}>
          <Stats items={[['$100 became', usd(d.blind.cash)], ['Trades', d.blind.all.n], ['Win rate', pct(d.blind.all.win)], ['Per $1 spent', `${signed(d.blind.all.per * 100, 1)}%`]]} />
          <Table head={['', '>Trades', '>Win rate', '>Per $1', '>Give or take']} rows={[...d.blind.month, ...d.blind.market, ...d.blind.tf].filter((x) => x.n).map((x) => [x.name, x.n, pct(x.win), <Num v={x.per}>{signed(x.per * 100, 1)}%</Num>, `${(x.err * 100).toFixed(1)}%`])} />
          <p className="mut">{d.blind.rounds.toLocaleString()} real rounds in time order. The bot saw nothing ahead of time and learned only from finished rounds. The 4c edge was chosen using November, so December is the fairer test. A result smaller than its "give or take" could be luck.</p></Card>}
        <Card title="Why the bot's losing trades lost"><Table head={['Cause', '>Trades', '>Result', '>If held']} empty="No losing trades yet." rows={(d.losses || []).map((x) => [x.name, x.n, <Num v={x.pnl}>{usd(x.pnl, true)}</Num>, x.hold == null ? '–' : <Num v={x.hold}>{usd(x.hold, true)}</Num>])} />
          <p className="mut">"If held" is what the same trades would have made without selling early.</p></Card>
        <Card title="Your Trading Guide" className="tall" sub="how the bot uses each lesson"><Table head={['Guide', 'Lesson', 'Use']} rows={PLAYBOOK.map(([pg, l, u]) => [<span className="mut nowrap">{pg}</span>, l, <span className={`nowrap ${TONE[u] || 'mut'}`}>{u}</span>])} />
          <p className="mut">Oscillators are left out of the decision because, as the guide says, they all repeat the same price move.</p></Card>
        <Card title="Lessons Being Tested" sub="profit per share, and rounds"><Table head={['Lesson', '>When it agreed', ">When it didn't"]} empty="Starts filling in once rounds are scored." rows={(d.guide || []).map((x) => [x.name, share(x.with), share(x.against)])} />
          {d.exits && <Stats items={[['Hold to the end', `${signed(d.exits.hold * 100, 1)}c`], ['Sell at +10c / -7c', `${signed(d.exits.sold * 100, 1)}c`], ['Rounds', d.exits.n]]} />}
          <p className="mut">Recorded on every round, traded or not. None of these decide trades yet. Don't read much into fewer than 100 rounds.</p></Card>
        <Card title="Is the bot more accurate than the market?" sub="forecast error, lower is better" right={<ChartTypeSwitcher value={type} onChange={setType} label="Accuracy" />}>
          <p className="ohlc"><span className="key" style={{ '--c': T.series[0] }}>Bot</span><span className="key" style={{ '--c': T.series[1] }}>Market price</span></p>
          {c.length > 1 ? <Chart points={c.map((p) => [p[0], p[1]])} bucket={Math.max(2, Math.ceil(c.at(-1)[0] / 40))} mode={type} theme={theme} motion={motion} height={210} name="Bot" lines={[{ name: 'Market', color: T.series[1], points: c.map((p) => [p[0], p[2]]) }]} xFmt={(x) => `Round ${Math.round(x)}`} yFmt={(v) => v.toFixed(3)} /> : <p className="mut pad">Appears after about 11 scored rounds.</p>}
          <Stats items={[['Bot', f3(d.brier.p)], ['Market', f3(d.brier.p_market)], ['Starting model', f3(d.brier.p_start)], ['Learned model', f3(d.brier.p_learn)], ['In use', d.promoted ? 'Learned' : 'Starting']]} />
        </Card>
        <Card title="When it says 80%, does it happen 80% of the time?"><Table head={['Bot said UP', 'It went UP', '>Gap', '>Rounds']} rows={d.calibration.map((x) => [pct(x.said), pct(x.was), `${signed((x.was - x.said) * 100)} pts`, x.n])} /></Card>
        <Card title="What the model has learned to weigh"><Table head={['Signal', '>Started at', '>Now']} rows={Object.keys(W).map((k) => [W[k], d.prior[k].toFixed(2), d.weights[k].toFixed(2)])} /><p className="mut">Learned weights only trade after 100 rounds, and only while they clearly beat both the starting ones and the market price.</p></Card>
        <Card title="Are the rules helping?" sub="rounds each rule blocked"><Table head={['Rule', '>Rounds', '>Would have won', '>Result per share']} rows={d.audit.map((x) => [x.name, x.n, pct(x.win), <Num v={x.per_share}>{signed(x.per_share * 100, 1)}c</Num>])} /></Card>
        <Card title="By time of day" sub="all rounds"><Table head={['Session', '>Rounds', '>Right side', '>Error', '>Crosses', '>Spread']} rows={d.sessions.map((x) => [x.name, x.n, pct(x.right), f3(x.brier), x.cross.toFixed(1), cents(x.spread, 1)])} /></Card>
        <Card title="Start Call"><Stats big items={[['Right', pct(d.start_call.right, 1)], ['Rounds', d.start_call.n]]} /></Card>
      </div>
    </div>
  );
}
