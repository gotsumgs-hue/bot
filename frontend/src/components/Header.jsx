import { BookOpen, CalendarDays, History, Layers, LayoutGrid, Palette, Settings } from 'lucide-react';
import { Toggle } from './ui.jsx';

export const TABS = [
  ['dashboard', 'Dashboard', LayoutGrid], ['learning', 'Learning & Research', BookOpen], ['activity', 'Activity & Audits', History], ['calendar', 'Daily Calendar', CalendarDays],
  ['strategies', 'Strategies', Layers], ['guardrails', 'Guardrails & Settings', Settings], ['themes', 'Themes & FX', Palette],
];

const Logo = () => (
  <svg width="32" height="30" viewBox="0 0 32 30" aria-hidden="true"><defs><linearGradient id="logo" x1="0" y1="1" x2="1" y2="0"><stop stopColor="var(--accent2b)" /><stop offset="1" stopColor="var(--accent)" /></linearGradient></defs>
    <g fill="url(#logo)"><rect x="2" y="20" width="5" height="9" rx="1" /><rect x="9" y="16" width="5" height="13" rx="1" /><rect x="16" y="18" width="5" height="11" rx="1" /><rect x="23" y="11" width="5" height="18" rx="1" /></g>
    <path d="M2 15 11 8l6 4L28 3M21.500 2.500H28.500V9.500" fill="none" stroke="url(#logo)" strokeWidth="2.200" strokeLinecap="round" strokeLinejoin="round" /></svg>
);

export function Header({ live, tab, setTab, act, api }) {
  const c = live?.cfg;
  const bot = !c ? ['CONNECTING', ''] : c.killed ? ['KILLED', 'bad'] : !c.bot_on ? ['PAUSED (PAPER)', 'amber'] : c.dry_run ? ['DRY RUN', 'amber'] : ['ARMED (PAPER)', 'amber'];
  const feed = !live ? ['–', ''] : live.demo ? ['MADE-UP MARKET', 'amber'] : !(live.price_ok && live.book) ? ['WAITING', 'bad'] : { ok: ['CONNECTED', 'good'], error: ['CHECK CONNECTION', 'bad'] }[live.account] || ['NOT CONNECTED', ''];
  return (
    <header>
      <div className="top">
        <h1><Logo /> TRADE-GARAGE <span>[by G]</span></h1>
        <div className="pills">
          <span className={`pill ${bot[1]}`}>BOT: <b>{bot[0]}</b></span>
          <button className={`pill ${feed[1]}`} onClick={() => setTab('guardrails')} title="Open account details">{live?.demo ? 'DEMO' : feed[0] === 'WAITING' ? 'POLYMARKET PRICES' : 'POLYMARKET US'}: <b>{feed[0]}</b></button>
          {c?.mode === 'practice' ? <span className="pill amber" title="Looser rules and limits, for paper trades only">GUARDRAILS: <b>PRACTICE</b></span> : <span className="pill bad">GUARDRAILS: <b>STRICT</b></span>}
          <span className="pill">NEXT TASK: <b>11:55 PM</b></span>
          <Toggle on={!!c?.dry_run} disabled={!c} onChange={(v) => act(api.settings({ dry_run: v }), v ? 'Dry run on: orders are checked and logged, not filled' : 'Dry run off')}>DRY RUN</Toggle>
        </div>
      </div>
      <nav>{TABS.map(([k, name, Icon]) => <button key={k} aria-current={tab === k ? 'page' : undefined} onClick={() => setTab(k)}><Icon size={17} />{name}</button>)}</nav>
    </header>
  );
}
