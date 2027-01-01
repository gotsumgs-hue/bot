# Working in this repository

- Commit and push every change to `main` as soon as its tests pass. The owner asked for this on 2027-01-01. No pull requests unless asked.
- This repository is public. Never commit keys, passwords, `.env` files, `data/` or `logs/`.
- Paper trading only. Don't add real-money orders or loosen `config/guardrails.json` unless the owner asks.

Tests: `python3 -m unittest discover tests`, and `npm test` in `frontend/`.
Dashboard: source in `frontend/src`, built into `web/` (not stored here) with `npm run build`.
Releases: every push to `main` is tested, built and published by `.github/workflows/release.yml`, and `launch.py` installs it on the owner's PC within minutes. A bad push reaches them, so check first.
Practice mode (`PRACTICE` in `bot/engine.py`) has looser limits for paper trades, at the owner's request on 2027-01-01.
