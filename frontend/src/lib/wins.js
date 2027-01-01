// Decides when to celebrate. It looks only at closed trades with a realized profit:
// submitting or filling an order never counts as a win.
export function createWinDetector() {
  let seen = null;
  return (closes) => {
    const fresh = seen ? closes.filter((t) => !seen.has(t.id)) : []; // trades from before the page opened stay quiet
    seen = seen || new Set();
    closes.forEach((t) => seen.add(t.id));
    return fresh.filter((t) => t.pnl > 0);
  };
}
