import { AreaChart, ChartCandlestick, LineChart } from 'lucide-react';
import { useLocal } from '../hooks/useLocal.js';

const TYPES = [['candle', 'Candle', ChartCandlestick], ['area', 'Area', AreaChart], ['line', 'Line', LineChart]];

// Each panel passes its own id, so every chart remembers its own type.
export const useChartType = (id, fallback) => useLocal(`chart.${id}`, fallback);

export function ChartTypeSwitcher({ value, onChange, label }) {
  return (
    <div className="seg" role="group" aria-label={`${label} chart type`}>
      {TYPES.map(([k, name, Icon]) => (
        <button key={k} aria-pressed={value === k} onClick={() => onChange(k)} title={name}><Icon size={14} /><span>{name}</span></button>
      ))}
    </div>
  );
}
