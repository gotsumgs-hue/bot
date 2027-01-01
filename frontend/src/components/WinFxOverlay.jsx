import { Bill } from '../themes/badges.jsx';

const NOTES = Array.from({ length: 36 }, (_, i) => ({ left: (i * 29) % 100, delay: ((i * 7) % 10) / 40, spin: ((i * 83) % 240) - 120, size: 34 + ((i * 11) % 4) * 9 }));
const SPOKES = Array.from({ length: 16 }, (_, i) => (i * Math.PI) / 8);

const Web = () => (
  <svg viewBox="-500 -500 1000 1000" className="fx-web">
    <g fill="none" stroke="#fff" strokeWidth="2.500">
      {SPOKES.map((a) => <line key={a} x2={500 * Math.cos(a)} y2={500 * Math.sin(a)} />)}
      {[70, 150, 240, 340, 450].map((r) => <path key={r} d={SPOKES.map((a, i) => { const b = a + Math.PI / 8, m = a + Math.PI / 16, p = (k, t) => `${(k * Math.cos(t)).toFixed(1)} ${(k * Math.sin(t)).toFixed(1)}`; return `${i ? '' : `M${p(r, a)}`}Q${p(r * 0.86, m)} ${p(r, b)}`; }).join('')} />)}
    </g>
  </svg>
);

// Only transform and opacity move, clicks pass straight through, and useFx removes it after 1000ms.
export function WinFxOverlay({ active, theme }) {
  if (!active) return null;
  const win = active.kind === 'win';
  return (
    <div key={active.key} className="fx" aria-hidden="true" data-fx={win ? theme.fx : 'fill'}>
      {!win || theme.fx === 'flash' ? <div className={win ? 'fx-flash win' : 'fx-flash'} /> : null}
      {win && theme.fx === 'web' && <><div className="fx-tint" /><Web /></>}
      {win && theme.fx === 'money' && NOTES.map((n, i) => <i key={i} className="fx-note" style={{ left: `${n.left}%`, animationDelay: `${n.delay}s`, '--spin': `${n.spin}deg` }}><Bill w={n.size} h={n.size * 0.53} /></i>)}
    </div>
  );
}
