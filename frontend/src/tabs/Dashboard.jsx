import { AuditLog } from '../components/AuditLog.jsx';
import { EnginePanel } from '../components/EnginePanel.jsx';
import { PerformanceChart } from '../components/PerformanceChart.jsx';
import { PriceChart } from '../components/PriceChart.jsx';
import { RiskCenter } from '../components/RiskCenter.jsx';
import { Checklist, OpenTrades, RoundCard } from '../components/Round.jsx';

export const Dashboard = (p) => (
  <div className="dash">
    <div className="col"><PriceChart {...p} /><PerformanceChart {...p} /><EnginePanel {...p} /><RoundCard {...p} /></div>
    <div className="col"><RiskCenter {...p} /><AuditLog {...p} /><OpenTrades {...p} /><Checklist {...p} /></div>
  </div>
);
