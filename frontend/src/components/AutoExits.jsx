import { SettingField } from './SettingField.jsx';
import { Card, Toggle } from './ui.jsx';

export function AutoExits({ live, act, api }) {
  const c = live.cfg.auto_exit, save = (k) => (v) => act(api.settings({ auto_exit: { [k]: v } }), 'Saved');
  return (
    <Card title="Automatic Stop and Take Profit" sub="every trade, bot and manual">
      <Toggle on={c.on} onChange={save('on')}>Use on every trade</Toggle>
      <SettingField label="Trailing stop: how far below the best price" value={c.trail} unit="c" onSave={save('trail')} />
      <SettingField label="First take profit: how far above the entry" value={c.take} unit="c" onSave={save('take')} />
      <SettingField label="Then keep it this far above the bot's win chance" value={c.lead} unit="c" onSave={save('lead')} />
      <p className="mut">Both only ever move up during a trade, never down. A fast drop can skip past the stop and sell lower.</p>
    </Card>
  );
}
