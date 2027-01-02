import { Pause, Pencil, Play, Zap } from 'lucide-react';
import { clock } from '../lib/format.js';
import { Card, Seg } from './ui.jsx';

export function EnginePanel({ live, act, api, openManual, charts, setCharts }) {
  const c = live.cfg, on = c.bot_on && !c.killed, wait = live.next_cycle - live.now;
  return (
    <Card title="Autonomous Market Watch & Trade Sessions" right={<div className="head-tools"><Seg value={charts} onChange={setCharts} options={[[1, '1 chart'], [2, '2 charts'], [3, '3 charts']]} label="Charts on screen" /><span className="pill">Next autonomous cycle: <b>{!on ? 'paused' : wait <= 1 ? 'now' : `${clock(live.next_cycle)} ET`}</b></span></div>}>
      <div className="row engine">
        <span className={`state ${on ? 'on' : ''}`}><i />{c.killed ? 'KILL SWITCH ON' : on ? 'FULLY AUTONOMOUS' : 'ENGINE PAUSED'}</span>
        <span className="mut grow small">{on ? <>Autonomous Engine: Active<br />Open trades: {live.open.length}{live.break_until ? <><br /><b className="amber">On a break until {clock(live.break_until)}</b></> : live.streak > 2 && <><br />Losses in a row: {live.streak}</>}</> : c.killed ? 'Turn it off in Guardrails & Settings.' : 'Still watching and learning, but not trading.'}</span>
        <button aria-pressed={c.dry_run} className="amber-btn" onClick={() => act(api.settings({ dry_run: !c.dry_run }), c.dry_run ? 'Dry run off' : 'Dry run on')}><Zap size={15} /> DRY RUN{c.dry_run ? ': ON' : ''}</button>
        <button onClick={() => act(api.settings({ bot_on: !c.bot_on }), c.bot_on ? 'Engine paused' : 'Engine resumed')}>{c.bot_on ? <Pause size={15} /> : <Play size={15} />} {c.bot_on ? 'PAUSE ENGINE' : 'RESUME ENGINE'}</button>
        <button onClick={() => openManual()}><Pencil size={15} /> MANUAL TRADE OVERRIDE</button>
      </div>
    </Card>
  );
}
