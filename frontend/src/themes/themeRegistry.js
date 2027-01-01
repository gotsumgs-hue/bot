import { CashBadge, DotBadge, SpiderBadge } from './badges.jsx';

// One entry per theme. `vars` become CSS variables; `chart` is what the canvas needs.
// Bull/bear pairs were checked for colour-blind separation on each background.
export const THEMES = {
  slate: {
    name: 'Default Slate', blurb: 'Clean slate and indigo console. A soft flash when an order fills.',
    vars: { bg1: '#131a2e', bg2: '#1d1b3f', card: '#1a2438', card2: '#222e46', line: '#33415e', ink: '#eef2fa', mut: '#a3b0c8', accent: '#8b7cff', accent2b: '#6aa8f5', accent2: '#f5b04c', good: '#4fd1a5', bad: '#ff8d88' },
    chart: { bull: '#1fa98f', bear: '#f0605a', series: ['#7c83ff', '#d9772f', '#1fa98f'], profile: ['#3f86bd', '#c08a35'], candle: 'plain' }, Tip: DotBadge, fx: 'flash',
  },
  spider: {
    name: 'Spider-Verse', blurb: 'Crimson, cobalt and midnight, with a web sweep on every win.',
    vars: { bg1: '#0c0a1c', bg2: '#2a0b1e', card: '#150f24', card2: '#211836', line: '#45305a', ink: '#f6f1ff', mut: '#b7a9cf', accent: '#f0384f', accent2b: '#4f8dff', accent2: '#5b9dff', good: '#6fb0ff', bad: '#ff8091' },
    chart: { bull: '#3b82f6', bear: '#e5263f', series: ['#f0384f', '#3b82f6', '#c9b6e8'], profile: ['#3b82f6', '#b3304c'], candle: 'plain' }, Tip: SpiderBadge, fx: 'web',
  },
  money: {
    name: 'Money Stack', blurb: 'Emerald and gold, banknote candles, and money rain on every win.',
    vars: { bg1: '#07110c', bg2: '#1b1a08', card: '#0c1a13', card2: '#14281d', line: '#2c4a38', ink: '#f2f8ee', mut: '#a5bda9', accent: '#e0b040', accent2b: '#3fc47c', accent2: '#e0b040', good: '#5fd692', bad: '#f5a35c' },
    chart: { bull: '#12874b', bear: '#c98f12', series: ['#1fa35a', '#e0b040', '#9fb8a5'], profile: ['#1fa35a', '#b98a24'], candle: 'bill' }, Tip: CashBadge, fx: 'money', rain: true,
  },
};
export const themeVars = (t) => Object.fromEntries(Object.entries(t.vars).map(([k, v]) => [`--${k}`, v]));
