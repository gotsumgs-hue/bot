import assert from 'node:assert/strict';
import test from 'node:test';
import { addTrade, mergeTicks } from './ticks.js';

const bar = { t: 600, o: 10, h: 12, l: 9, c: 11, v: 5 };
test('trades move the current candle without double counting volume', () => {
  const m = new Map();
  addTrade(m, 610, 13, 1); addTrade(m, 620, 8, 2);
  assert.deepEqual(mergeTicks([bar], m, 60, 8, 620), [{ t: 600, o: 10, h: 13, l: 8, c: 8, v: 5 }]);
  assert.equal(bar.h, 12);
});
test('a new minute opens a new candle, and longer candles combine minutes', () => {
  const m = new Map();
  addTrade(m, 661, 14, 1); addTrade(m, 725, 15, 2);
  assert.deepEqual(mergeTicks([bar], m, 60, 15, 725).map((b) => [b.t, b.c, b.v]), [[600, 11, 5], [660, 14, 1], [720, 15, 2]]);
  assert.deepEqual(mergeTicks([bar], m, 300, 15, 725), [{ t: 600, o: 10, h: 15, l: 9, c: 15, v: 5 }]);
});
test('works from the bot price alone when the stream is down', () => {
  assert.equal(mergeTicks([bar], new Map(), 60, 11.5, 665).length, 2);
});
