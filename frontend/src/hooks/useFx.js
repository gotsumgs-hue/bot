import { useCallback, useEffect, useRef, useState } from 'react';
import { createWinDetector } from '../lib/wins.js';
import { useLocal } from './useLocal.js';

export const FX_MS = 1000;

export function useReducedMotion() {
  const q = '(prefers-reduced-motion: reduce)';
  const [v, set] = useState(() => matchMedia(q).matches);
  useEffect(() => {
    const m = matchMedia(q), f = () => set(m.matches);
    m.addEventListener('change', f);
    return () => m.removeEventListener('change', f);
  }, []);
  return v;
}

export function useFx(live) {
  const reduced = useReducedMotion();
  const [muted, setMuted] = useLocal('fx.muted', false);
  const [wins, setWins] = useLocal('fx.wins', true);
  const [active, setActive] = useState(null); // {kind:'win'|'fill', key}
  const detect = useRef(null);
  const fills = useRef(null);
  const timer = useRef();
  const motion = !muted && !reduced;

  const play = useCallback((kind) => {
    clearTimeout(timer.current);
    setActive({ kind, key: Date.now() });
    timer.current = setTimeout(() => setActive(null), FX_MS);
  }, []);
  useEffect(() => () => clearTimeout(timer.current), []);

  useEffect(() => {
    if (!live) return;
    detect.current ??= createWinDetector();
    const won = detect.current(live.closes);
    const newest = live.marks[0]?.id ?? 0;
    const filled = fills.current != null && newest > fills.current;
    fills.current = newest;
    if (!motion) return;
    if (won.length && wins) play('win');
    else if (filled) play('fill');
  }, [live, motion, wins, play]);

  return { active, motion, muted, setMuted, wins, setWins, reduced, test: () => motion && play('win') };
}
