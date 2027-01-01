import { useEffect, useState } from 'react';
import { addTrade } from '../lib/ticks.js';

const URL = 'wss://ws-feed.exchange.coinbase.com';
const OFF = { on: false, price: null, at: null, minutes: new Map() };

/* Coinbase's public trade stream, straight into the browser: no account or key.
   Redraws at most 10 times a second. While it is down, callers fall back to the bot's own prices. */
export function useCoinbase(enabled) {
  const [state, set] = useState(OFF);
  useEffect(() => {
    if (!enabled) { set(OFF); return; }
    let ws, retry, wait = 1000, heard = 0, fresh = false, closed = false;
    let price = null, at = null;
    const minutes = new Map();
    const down = () => { price = null; set({ on: false, price: null, at: null, minutes: new Map(minutes) }); };
    const open = () => {
      heard = Date.now();
      const s = ws = new WebSocket(URL);
      s.onopen = () => s.send(JSON.stringify({ type: 'subscribe', product_ids: ['BTC-USD'], channels: ['matches', 'heartbeat'] }));
      s.onmessage = (e) => {
        if (s !== ws) return;
        heard = Date.now();
        const m = JSON.parse(e.data);
        if (m.type !== 'match' && m.type !== 'last_match') return;
        price = +m.price; at = Date.parse(m.time) / 1000; fresh = true; wait = 1000;
        if (m.type === 'match') addTrade(minutes, at, price, +m.size);
      };
      s.onclose = () => { if (closed || s !== ws) return; down(); retry = setTimeout(open, wait); wait = Math.min(30000, wait * 2); };
    };
    open();
    const draw = setInterval(() => { if (fresh) { fresh = false; set({ on: true, price, at, minutes: new Map(minutes) }); } }, 100);
    // Heartbeats come every second, so 10 silent seconds means the connection is dead.
    const watch = setInterval(() => { if (Date.now() - heard > 10000 && ws.readyState < 2) { const s = ws; ws = null; s.close(); down(); open(); } }, 2000);
    return () => { closed = true; clearInterval(draw); clearInterval(watch); clearTimeout(retry); ws?.close(); };
  }, [enabled]);
  return state;
}
