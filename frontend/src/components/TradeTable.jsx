import { cents, clock, sideName, usd } from '../lib/format.js';
import { Num, Table } from './ui.jsx';

export const TradeTable = ({ trades, empty }) => (
  <Table head={['Opened', 'Who', 'Trade', '>Shares', '>In', '>Out', '>Stop', '>Target', '>Fees', '>P&L', '>If held', 'Ended', 'Why it was taken']} empty={empty || 'No trades yet. The bot waits for a setup that passes every rule, which can take a while.'} rows={trades.map((t) => ({
    key: t.id, cells: [<span className="mut nowrap">{t.day ? `${t.day.slice(5)} ` : ''}{clock(t.ts_open, true)}</span>, t.source === 'bot' ? 'Bot' : 'You', <span className="nowrap">{t.tf} {sideName(t.side)}</span>, t.qty.toFixed(1), cents(t.entry, 1), cents(t.exit_px, 1), cents(t.stop_px), cents(t.take_px), usd(t.fees),
      <Num v={t.pnl}>{usd(t.pnl, true)}</Num>, usd(t.hold_pnl, true), t.reason || 'open', <span className="mut">{t.why}</span>],
  }))} />
);
