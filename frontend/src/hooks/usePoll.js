import { useCallback, useEffect, useRef, useState } from 'react';

// Polls fn and ignores answers that arrive after the inputs have changed.
export function usePoll(fn, ms, deps = []) {
  const [state, set] = useState({ data: null, error: null });
  const run = useRef(0);
  const load = useCallback(async () => {
    const id = run.current;
    try { const data = await fn(); if (id === run.current) set({ data, error: null }); }
    catch (error) { if (id === run.current) set((s) => ({ ...s, error })); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(() => {
    run.current += 1;
    load();
    const t = setInterval(load, ms);
    return () => { run.current += 1; clearInterval(t); };
  }, [load, ms]);
  return { ...state, reload: load };
}
