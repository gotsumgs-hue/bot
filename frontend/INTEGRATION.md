# Using these components in the original TradeGarage app

That app's `App.jsx` and backend weren't available when this was built, so nothing here has been tested against them.

## What moves over as is

| Path | Needs |
|---|---|
| `src/themes/` | nothing |
| `src/components/ChartTypeSwitcher.jsx` + `src/hooks/useLocal.js` | `lucide-react` |
| `src/components/Chart.jsx` + `src/lib/series.js` | a `theme` from `themeRegistry.js`; `bars` as `{t,o,h,l,c,v}` or `points` as `[x,y]` |
| `src/components/WinFxOverlay.jsx` + `src/hooks/useFx.js` + `src/lib/wins.js` | `closes` and `marks`, below |

All backend URLs are in `src/api/client.js`.

## Backend fields win detection needs

`SUBMITTED_PAPER` only says an order went in. It can't tell a win from a loss, so it must not trigger a celebration. The frontend needs a list of closed trades:

```json
{ "closes": [{ "id": 42, "pnl": 1.53, "ts_close": 1798794360.2 }], "marks": [{ "id": 43 }] }
```

- `id`: unique and stable per trade. It is how one win plays once.
- `pnl`: realized profit after fees, set only when the trade is fully closed.
- `marks[0].id`: the newest opened trade, used for the fill flash.

If the original `trade_outcomes.jsonl` lacks these, this is the row this bot writes:

```json
{"event":"TRADE_CLOSED","trade_id":42,"ts":1798794360.2,"symbol":"BTC-UPDOWN-5M","side":"up","source":"bot","cost":2.0,"realized_pnl":1.53,"win":true,"exit_reason":"settled UP"}
```

For Alpaca, `realized_pnl` has to come from matching a sell fill to its buy. An accepted order is not enough.

## Routes this bot serves under the original names

- `GET /api/paper/guard/status`: limits, `orders`, `last_order_by_symbol`, `dry_run`, `armed`, `blocked_reason`.
- `POST /api/paper/orders/submit`: same body as the handoff. `status` is `SUBMITTED_PAPER`, `DRY_RUN_APPROVED`, `BLOCKED_GUARDRAIL`, `ACCEPTED_LIMIT` or `REJECTED`. Symbols are `BTC-UPDOWN-5M` and `BTC-UPDOWN-15M`, sides `up` and `down`. `BTC/USD` is rejected, because this engine doesn't trade spot Bitcoin.

The field names beyond those in the handoff document are this bot's own. Compare them with the original before swapping backends.
