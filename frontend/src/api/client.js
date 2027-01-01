// The only file that knows backend URLs. Point these at another TradeGarage backend to reuse the UI.
async function call(url, opts) {
  const r = await fetch(url, opts);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || `Request failed (${r.status})`);
  return j;
}
const post = (url, body) => call(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });

export const api = {
  live: (tf) => call(`/api/live?tf=${tf}`),
  guard: () => call('/api/paper/guard/status'),
  candles: (g) => call(`/api/candles?g=${g}`),
  performance: () => call('/api/performance'),
  learning: () => call('/api/learning'),
  calendar: () => call('/api/calendar'),
  trades: () => call('/api/trades'),
  activity: (kind = '') => call(`/api/activity?kind=${kind}`),
  account: () => call('/api/account'),
  ready: () => call('/api/ready'),
  submit: ({ tf, side, usd, limit, expect }) =>
    post('/api/paper/orders/submit', {
      symbol: `BTC-UPDOWN-${tf.toUpperCase()}`, side, notional_usd: usd, time_in_force: 'gtc', dry_run: false, strategy: 'manual', limit, expect,
    }),
  sell: (id, frac = 1) => post('/api/sell', { id, frac }),
  cancel: (id) => post('/api/cancel', { id }),
  kill: (on) => post('/api/kill', { on }),
  settings: (patch) => post('/api/settings', patch),
};
