// The Bitcoin rounds Polymarket US offers: [id, button, title].
export const ROUNDS = [['5m', '5 Min', '5m'], ['15m', '15 Min', '15m'], ['1h', '1 Hour', 'Hourly']];
// Polymarket's own chart views, then plain candles. `candles` is the size in seconds to download.
export const VIEWS = {
  live: { name: 'Live' }, round: { name: 'This round' }, '24h': { name: '24 hours', candles: 300, bars: 288 },
  60: { name: '1m candles', candles: 60, bars: 120 }, 300: { name: '5m candles', candles: 300, bars: 110 }, 3600: { name: '1h candles', candles: 3600, bars: 110 }, 86400: { name: 'Daily candles', candles: 86400, bars: 110 },
};
