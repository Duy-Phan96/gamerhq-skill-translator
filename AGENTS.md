# GamerHQ Translator repository instructions

- Answer the owner in German; everything members see in Discord is English.
- Never ask for tokens, passwords or `.env` contents.
- This repository never deploys. Staging first; Production and any server change only after the owner's explicit approval.
- The bot integration belongs to `Duy-Phan96/GamerHQ`: own PR against `develop`, following its `AGENTS.md`.
- Message texts never appear in logs, errors or audit entries.
- The service stays reachable only inside the bot's Docker network and makes no outgoing requests.
- `models.lock.json` changes only through `service/tools/update_models.py` and `measure_memory.py`.
- Update README, ROADMAP and CHANGELOG in the same change.
