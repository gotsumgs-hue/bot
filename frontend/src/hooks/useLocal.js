import { useState } from 'react';

export function useLocal(key, initial) {
  const k = `tg.${key}`;
  const [v, set] = useState(() => {
    try { const s = localStorage.getItem(k); return s == null ? initial : JSON.parse(s); } catch { return initial; }
  });
  return [v, (x) => { set(x); try { localStorage.setItem(k, JSON.stringify(x)); } catch { /* private window: just don't persist */ } }];
}
