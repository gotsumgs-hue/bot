import test from 'node:test';
import assert from 'node:assert';
import { createWinDetector } from './wins.js';
import { toCandles } from './series.js';

test('celebrates only new, profitable, closed trades, once each', () => {
  const d = createWinDetector();
  assert.deepEqual(d([{ id: 1, pnl: 5 }]), []);
  assert.deepEqual(d([{ id: 2, pnl: -3 }, { id: 1, pnl: 5 }]), []);
  assert.equal(d([{ id: 3, pnl: 1 }, { id: 2, pnl: -3 }]).length, 1);
  assert.deepEqual(d([{ id: 3, pnl: 1 }]), []);
  assert.equal(createWinDetector()([]).length, 0);
});

test('a first win after an empty start still counts', () => {
  const d = createWinDetector();
  d([]);
  assert.equal(d([{ id: 1, pnl: 2 }]).length, 1);
});

test('points become candles that open where the last one closed', () => {
  const c = toCandles([[0, 1], [5, 3], [12, 2]], 10);
  assert.deepEqual(c.map(({ o, h, l, c }) => [o, h, l, c]), [[1, 3, 1, 3], [3, 3, 2, 2]]);
});
