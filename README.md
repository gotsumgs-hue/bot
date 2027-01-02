# Trade-Garage paper bot

Practice trading on Polymarket "BTC Up or Down" 5 and 15 minute rounds, at live prices, with pretend money.

It cannot place a real order. You can connect a Polymarket US account so it shows your balance, but it only reads it. Paper trades show up here, not on polymarket.us, because Polymarket has no practice mode.

## Start it (Windows)

1. Install Python 3.10 or newer from python.org if you don't have it. Nothing else needs installing.
2. Unzip this folder anywhere.
3. Double-click `start.bat`. Your browser opens http://127.0.0.1:8600. Leave the black window open.

From then on it updates itself. New versions are tested and published by GitHub, installed when no trade is open (or after 15 minutes), and the open page reloads. Your trades, settings and `config/guardrails.json` are kept. To turn updates off, run `start.bat --no-update`.

## Trading modes

- **Practice** (the default): a 90% win chance or better, where fees are lowest, with looser limits so there are enough paper trades to learn from. $5 a trade, $25 daily loss, 100 bot orders a day, and up to three rounds (5-minute, 15-minute, hourly) at once.
- **Strict**: the guide's full checklist with the limits in `config/guardrails.json`.

To test rules on past rounds, run `python -m tools.replay --days 4`. It shows each result next to how often chance does as well.

`python -m tools.blind FILES` trades saved months in time order without looking ahead, learning only from finished rounds. The result is in the Learning tab. Save files with `python -m tools.replay --days 2 --skip 30 --save FILE`.

After 7 bot losses in a row the bot stops trading for 2 hours. It keeps watching, scoring and learning. Change this in the Strategies tab.

The Moon rules from @hedgeorsink's video are scored in the Learning tab and can be switched on as a filter in the Strategies tab. They start off: over 30 days of real rounds they didn't help.

Every trade, yours or the bot's, gets a trailing stop 20c below its best price and a take profit that rises with the bot's win chance. Neither can go down during a trade. Change the distances in the Strategies tab. A fast drop can sell below the stop.

Keep the black window open: the bot only trades while it is running. Everything is saved in `data/`.

`start-demo.bat` runs a made-up market at 10x speed so you can learn the screen. Close the real one first. Its results mean nothing.

### Starting from a copy of this repository

The built dashboard (`web/`) isn't stored here, so build it once. You need Node.js:

    cd frontend
    npm install
    npm run build

Then double-click `start.bat`. The zip download already includes it.

## Connect your Polymarket US account (optional, read-only)

1. Get your identity approved in the Polymarket US app.
2. Sign in at https://polymarket.us/developer the same way as in the app, and create a key. The Secret Key is shown only once.
3. Double-click `connect-polymarket.bat` and paste both parts. The bot tests the key before saving it.

Your balance appears in **Guardrails & Settings**. The key is saved in your user folder (`.trade-garage/polymarket-us.json`), not in this project. The bot only reads your balance and positions, but the key itself may be able to trade, so treat it like a password. To disconnect, delete that file and delete the key on the same Polymarket page.

## How it decides

It estimates the chance of UP from how far Bitcoin is from the line, how much time is left and how jumpy the price is, then blends that with the market's own price. It trades only when every line of the checklist passes:

| Rule | Default | From your guide |
|---|---|---|
| Entry window (5m) | 60-120 seconds left | p. 22 |
| Win chance | 80% or more | your target |
| Edge after fees | 5c or more | p. 22 |
| Z distance | 1 or more, on the right side | p. 22 |
| 30s and 60s momentum | both agree | p. 22 |
| Spread | 2c or less | p. 22 |
| Line crosses | 4 or fewer | p. 15 |
| Data | under 5 seconds old, clock within 3 seconds | p. 20 |

It holds to the result unless you switch on exits in Settings.

## Paper fills

A buy takes the real sellers in the order book, level by level, and pays the listed taker fee. Sells take real buyers. Results come from Polymarket's official settlement, never from a guess. Real orders could still do worse: this can't model your network delay or other traders reacting to you.

## Guardrails: `config/guardrails.json`

Same limits as your handoff document: $25 a trade, $5 lost a day, 6 bot orders a day, 20 minutes between them. Open trades count toward the $5 as if they will lose, so most trades end up at $5 or less. Your manual trades share the dollar limits but not the order count or wait.

## Check the strategy on past rounds

    python -m tools.backtest --hours 6

First run, 285 real Polymarket US rounds ending January 1, 2027:

| Approach | Trades | Won | Needed to break even | Result |
|---|---|---|---|---|
| Any round, favoured side | 285 | 82% | 83% | -0.5% |
| Win chance 80%+, ignoring price | 237 | 95% | 94% | +0.5% |
| The bot's rules, edge 0c+ | 14 | 71% | 86% | -16.7% |
| The bot's rules, edge 5c+ (default) | 2 | 0% | 68% | -100% |

The market's own price was a better forecast than the bot (error 0.093 vs 0.097). One day is too short to prove anything, but it shows no edge yet. An 80% win rate is easy to reach here and does not by itself make money.

## Tests

    python -m unittest discover tests

## The dashboard

- **DRY RUN** checks and logs every order without filling it. **PAUSE ENGINE** stops new bot trades but keeps learning. The kill switch is in Guardrails & Settings.
- Each chart has its own Candle / Area / Line switch and remembers it.
- The price chart listens to Coinbase's public trade stream, so it moves with every trade. If the stream drops, it uses the bot's own once-a-second prices and keeps reconnecting.
- **Learning & Research** lists every lesson in the trading guide and how the bot uses it. Lessons marked "Testing" are recorded and scored on every round, but don't decide trades.
- **Themes & FX** has three themes and the win celebrations. Only a trade that closes with a profit sets one off.
- **Clear** in the audit log hides entries on screen. It never deletes anything.

Files written to `logs/`: `paper_order_audit.jsonl`, `guardrail_state.json`, `trade_outcomes.jsonl`, and `daily_calendar.json` (at 11:55 PM Eastern, if the bot is running).

To change the interface you need Node.js: `cd frontend`, `npm install`, `npm run dev`. `npm run build` updates what the bot serves. To reuse it in the original TradeGarage app, see `frontend/INTEGRATION.md`.

## Which Polymarket?

Prices come from international Polymarket because its public feed is live. Polymarket US lets its public feed run up to 30 seconds behind, which would hand a practice bot fake wins. The two were 1-3c apart when compared. Fees are charged at the Polymarket US rate (0.11 x price x (1 - price) a share), since that is what your account pays. The two venues settle on slightly different Bitcoin averages, so a very close round can end differently.

`start.bat --venue us` uses Polymarket US anyway. It refuses prices over 5 seconds old, so it trades less and manual orders often have to be retried. Live US prices need an API key, which belongs to the real-money step.

`--port 8700` changes the port.
