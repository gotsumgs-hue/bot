import { Sparkles } from 'lucide-react';
import { Card, Toggle } from '../components/ui.jsx';
import { THEMES, themeVars } from '../themes/themeRegistry.js';

const PREVIEW = 'M0 46 18 38 34 42 52 26 70 31 90 14 112 20';
export function Themes({ themeId, setThemeId, fx }) {
  return (
    <div className="col">
      <Card title="Visual Theme"><div className="themes">{Object.entries(THEMES).map(([id, t]) => (
        <button key={id} aria-pressed={id === themeId} onClick={() => setThemeId(id)} style={themeVars(t)}>
          <span className="swatch"><svg viewBox="0 0 130 56" preserveAspectRatio="none"><path d={`${PREVIEW}V56H0z`} fill={t.chart.series[0]} opacity=".25" /><path d={PREVIEW} fill="none" stroke={t.chart.series[0]} strokeWidth="2" /></svg><span><t.Tip color={t.chart.series[0]} /></span></span>
          <b>{t.name}</b><small>{t.blurb}</small></button>))}</div></Card>
      <Card title="Win Celebrations">
        <Toggle on={!fx.muted} onChange={(v) => fx.setMuted(!v)}>All effects</Toggle>
        <Toggle on={fx.wins} disabled={fx.muted} onChange={fx.setWins}>Play a 1-second celebration when a trade closes with a profit</Toggle>
        <button onClick={fx.test} disabled={!fx.motion}><Sparkles size={15} /> Test Win FX (1s)</button>
        <p className="mut">{fx.reduced ? 'Your computer is set to reduce motion, so effects stay off.' : fx.muted ? 'Effects are muted.' : 'Only realized profit sets it off. Placing or filling an order never does.'}</p></Card>
    </div>
  );
}
