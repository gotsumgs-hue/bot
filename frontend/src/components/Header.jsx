import { BarChart3, BookOpen, CalendarDays, History, Layers, LayoutGrid, Palette, Settings } from 'lucide-react';
import { Toggle } from './ui.jsx';

export const TABS = [
  ['dashboard', 'Dashboard', LayoutGrid], ['learning', 'Learning & Research', BookOpen], ['activity', 'Activity & Audits', History], ['calendar', 'Daily Calendar', CalendarDays],
  ['strategies', 'Strategies', Layers], ['guardrails', 'Guardrails & Settings', Settings], ['themes', 'Themes & FX', Palette],
];

export function Header({ live, tab, setTab, act, api }) {
  const c = live?.cfg;
  const bot = !c ? ['CONNECTING', ''] : c.killed ? ['KILLED', 'bad'] : !c.bot_on ? ['PAUSED (PAPER)', 'amber'] : c.dry_run ? ['DRY RUN', 'amber'] : ['ARMED (PAPER)', 'amber'];
  const feed = !live ? ['–', ''] : live.demo ? ['MADE-UP MARKET', 'amber'] : live.price_ok && live.book ? ['LIVE', 'good'] : ['WAITING', 'bad'];
  return (
    <header>
      <div className="top">
        <h1><BarChart3 size={26} /> TRADE-GARAGE <span>[by G]</span></h1>
        <div className="pills">
          <span className={`pill ${bot[1]}`}>BOT: <b>{bot[0]}</b></span>
          <span className={`pill ${feed[1]}`}>{live?.demo ? 'DEMO' : 'POLYMARKET PRICES'}: <b>{feed[0]}</b></span>
          <span className="pill bad">GUARDRAILS: <b>STRICT</b></span>
          <span className="pill">NEXT TASK: <b>11:55 PM</b></span>
          <Toggle on={!!c?.dry_run} disabled={!c} onChange={(v) => act(api.settings({ dry_run: v }), v ? 'Dry run on: orders are checked and logged, not filled' : 'Dry run off')}>DRY RUN</Toggle>
        </div>
      </div>
      <nav>{TABS.map(([k, name, Icon]) => <button key={k} aria-current={tab === k ? 'page' : undefined} onClick={() => setTab(k)}><Icon size={17} />{name}</button>)}</nav>
    </header>
  );
}
