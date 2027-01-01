# Working in this repository

- Commit and push every change to `main` as soon as its tests pass. The owner asked for this on 2027-01-01. No pull requests unless asked.
- This repository is public. Never commit keys, passwords, `.env` files, `data/` or `logs/`.
- Paper trading only. Don't add real-money orders or loosen `config/guardrails.json` unless the owner asks.

Tests: `python3 -m unittest discover tests`, and `npm test` in `frontend/`.
Dashboard: source in `frontend/src`, built into `web/` (not stored here) with `npm run build`.
