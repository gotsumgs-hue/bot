import { useEffect, useRef, useState } from 'react';
import { api } from './api/client.js';
import { Header } from './components/Header.jsx';
import { ManualTrade } from './components/ManualTrade.jsx';
import { WinFxOverlay } from './components/WinFxOverlay.jsx';
import { useFx } from './hooks/useFx.js';
import { useLocal } from './hooks/useLocal.js';
import { usePoll } from './hooks/usePoll.js';
import { Activity } from './tabs/Activity.jsx';
import { CalendarTab } from './tabs/CalendarTab.jsx';
import { Dashboard } from './tabs/Dashboard.jsx';
import { Guardrails } from './tabs/Guardrails.jsx';
import { Learning } from './tabs/Learning.jsx';
import { Strategies } from './tabs/Strategies.jsx';
import { Themes } from './tabs/Themes.jsx';
import { THEMES, themeVars } from './themes/themeRegistry.js';

const VIEWS = { dashboard: Dashboard, learning: Learning, activity: Activity, calendar: CalendarTab, strategies: Strategies, guardrails: Guardrails, themes: Themes };

export default function App() {
  const [tab, setTab] = useState(() => (VIEWS[location.hash.slice(1)] ? location.hash.slice(1) : 'dashboard'));
  const [tf, setTf] = useLocal('round', '5m'), [savedTheme, setThemeId] = useLocal('theme', 'slate');
  const [manual, setManual] = useState(null), version = useRef(null), [toast, setToast] = useState(null), busy = useRef(false), timer = useRef();
  const { data: live, error, reload } = usePoll(() => api.live(tf), 1000, [tf]);
  const themeId = THEMES[savedTheme] ? savedTheme : 'slate', theme = THEMES[themeId], fx = useFx(live);

  useEffect(() => {
    const root = document.documentElement;
    Object.entries({ ...themeVars(theme), '--bull': theme.chart.bull, '--bear': theme.chart.bear }).forEach(([k, v]) => root.style.setProperty(k, v));
    root.dataset.theme = themeId;
  }, [theme, themeId]);
  // The bot restarts itself after an update. Load the new page when that happens.
  useEffect(() => {
    if (!live?.version) return;
    if (version.current && version.current !== live.version) location.reload();
    version.current = live.version;
  }, [live?.version]);
  useEffect(() => { history.replaceState(null, '', `#${tab}`); }, [tab]);

  // Runs one action at a time so a double click can't place two orders.
  const act = async (promise, done) => {
    if (busy.current) { promise.catch(() => {}); return; }
    busy.current = true;
    let text;
    try { const r = await promise; text = done || (typeof r === 'string' ? r : 'Done'); } catch (e) { text = e.message; }
    busy.current = false;
    setToast(text); clearTimeout(timer.current); timer.current = setTimeout(() => setToast(null), 4500);
    reload();
  };
  const View = VIEWS[tab];
  const notes = [live?.demo && 'DEMO: made-up market. These results say nothing about real trading.', error && 'Lost contact with the bot. Check that its window is still open.', ...Object.entries(live?.errors || {}).map(([k, v]) => `${k}: ${v}`)].filter(Boolean);
  const props = { live, tf, setTf, api, act, theme, themeId, setThemeId, fx, motion: fx.motion, openManual: (t) => { if (t?.tf) setTf(t.tf); setManual({ side: t?.side }); } };
  return (
    <>
      <Header {...{ live, tab, setTab, act, api }} />
      {notes.length > 0 && <div className="notes" role="status">{notes.join('   |   ')}</div>}
      <main>{live ? <View {...props} /> : <p className="mut pad">{error ? 'Waiting for the bot…' : 'Loading…'}</p>}</main>
      {live && <footer className="mut small">Version: {live.build}{Math.abs(live.clock_off) > 2 && `. Your PC's clock is ${Math.abs(live.clock_off).toFixed(0)}s ${live.clock_off > 0 ? 'fast' : 'slow'}; the bot uses the real time instead.`}</footer>}
      {manual && live && <ManualTrade {...props} first={manual.side} onClose={() => setManual(null)} />}
      <WinFxOverlay active={fx.active} theme={theme} />
      <div className={`toast ${toast ? 'show' : ''}`} role="status" popover="manual" ref={(n) => { if (n?.showPopover) { toast ? n.showPopover() : n.hidePopover(); } }}>{toast}</div>
    </>
  );
}
