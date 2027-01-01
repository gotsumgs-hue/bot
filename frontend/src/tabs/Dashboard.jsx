import { AuditLog } from '../components/AuditLog.jsx';
import { EnginePanel } from '../components/EnginePanel.jsx';
import { PerformanceChart } from '../components/PerformanceChart.jsx';
import { PriceChart } from '../components/PriceChart.jsx';
import { RiskCenter } from '../components/RiskCenter.jsx';
import { Checklist, OpenTrades, RoundCard } from '../components/Round.jsx';
import { useLocal } from '../hooks/useLocal.js';

const PANELS = [['a', '5m'], ['b', '15m'], ['c', '1h']];

// The main panels fill one screen; the round's details sit below.
export function Dashboard(p) {
  const [charts, setCharts] = useLocal('charts', 2);
  return (
    <>
      <div className={`dash charts${charts}`}>
        <div className="col">{PANELS.slice(0, charts).map(([id, tf]) => <PriceChart key={id} {...p} id={id} start={tf} height="fill" />)}
          {charts === 1 && <PerformanceChart {...p} height="fill" />}<EnginePanel {...p} charts={charts} setCharts={setCharts} /></div>
        <div className="col"><RiskCenter {...p} /><OpenTrades {...p} /><AuditLog {...p} /></div>
      </div>
      <div className="more">{charts > 1 && <PerformanceChart {...p} />}<RoundCard {...p} /><Checklist {...p} /></div>
    </>
  );
}
