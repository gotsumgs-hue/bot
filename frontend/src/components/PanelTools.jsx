import { Maximize2, Minimize2, Settings } from 'lucide-react';
import { useEffect, useState } from 'react';

export function useExpanded() {
  const [big, setBig] = useState(false);
  useEffect(() => {
    if (!big) return;
    const f = (e) => e.key === 'Escape' && setBig(false);
    addEventListener('keydown', f);
    return () => removeEventListener('keydown', f);
  }, [big]);
  return [big, setBig];
}

export const ExpandButton = ({ big, setBig, label }) => (
  <button className="icon" onClick={() => setBig(!big)} aria-label={`${big ? 'Shrink' : 'Expand'} ${label}`} title={big ? 'Shrink (Esc)' : 'Expand'}>{big ? <Minimize2 size={16} /> : <Maximize2 size={16} />}</button>
);

// options: [[key, text]]; value: { key: boolean }
export const ChartOptions = ({ options, value, onChange }) => (
  <details className="menu" onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) e.currentTarget.open = false; }}>
    <summary className="icon" aria-label="Chart options" title="Chart options"><Settings size={16} /></summary>
    <div tabIndex={-1}>{options.map(([k, text]) => <label key={k}><input type="checkbox" checked={value[k]} onChange={(e) => onChange({ ...value, [k]: e.target.checked })} /> {text}</label>)}</div>
  </details>
);
