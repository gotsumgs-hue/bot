import { useSyncExternalStore } from 'react';
import { addTrade } from '../lib/ticks.js';

const URL = 'wss://ws-feed.exchange.coinbase.com';
let state = { on: false, price: null, at: null, minutes: new Map(), seconds: [] };
const listeners = new Set();
let stopStream = null;
const publish = (s) => { state = s; listeners.forEach((f) => f()); };

/* Coinbase's public trade stream, straight into the browser: no account or key. One connection is
   shared by every chart. Redraws at most 10 times a second. While it is down, charts fall back to
   the bot's own prices. */
function startStream() {
  let ws, retry, wait = 1000, heard = 0, fresh = false, closed = false, price = null, at = null;
  const minutes = new Map();
  let seconds = []; // last price of each recent second, for the Live view
  const copy = (on) => ({ on, price: on ? price : null, at: on ? at : null, minutes: new Map(minutes), seconds });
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
      if (m.type === 'match') {
        addTrade(minutes, at, price, +m.size);
        seconds = [...seconds.slice(-400), [at, price]];
      }
    };
    s.onclose = () => { if (closed || s !== ws) return; publish(copy(false)); retry = setTimeout(open, wait); wait = Math.min(30000, wait * 2); };
  };
  open();
  const draw = setInterval(() => { if (fresh) { fresh = false; publish(copy(true)); } }, 100);
  // Heartbeats come every second, so 10 silent seconds means the connection is dead.
  const watch = setInterval(() => { if (Date.now() - heard > 10000 && ws && ws.readyState < 2) { const s = ws; ws = null; s.close(); publish(copy(false)); open(); } }, 2000);
  return () => { closed = true; clearInterval(draw); clearInterval(watch); clearTimeout(retry); ws?.close(); publish({ ...copy(false) }); };
}

const subscribe = (f) => {
  listeners.add(f);
  stopStream ??= startStream();
  return () => { listeners.delete(f); if (!listeners.size) { stopStream?.(); stopStream = null; } };
};
const nothing = () => () => {};
export const useCoinbase = (enabled) => useSyncExternalStore(enabled ? subscribe : nothing, () => state);
