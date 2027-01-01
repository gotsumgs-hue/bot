import { AuditLog } from '../components/AuditLog.jsx';
import { EnginePanel } from '../components/EnginePanel.jsx';
import { PerformanceChart } from '../components/PerformanceChart.jsx';
import { PriceChart } from '../components/PriceChart.jsx';
import { RiskCenter } from '../components/RiskCenter.jsx';
import { Checklist, OpenTrades, RoundCard } from '../components/Round.jsx';

// The first five panels fill one screen; the round's details sit below.
export const Dashboard = (p) => (
  <>
    <div className="dash">
      <div className="col"><PriceChart {...p} height="fill" /><PerformanceChart {...p} height="fill" /><EnginePanel {...p} /></div>
      <div className="col"><RiskCenter {...p} /><AuditLog {...p} /></div>
    </div>
    <div className="more"><RoundCard {...p} /><Checklist {...p} /><OpenTrades {...p} /></div>
  </>
);
