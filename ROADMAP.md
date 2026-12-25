# Roadmap

_Last updated: 2026-12-25_

| Step | State |
| --- | --- |
| Translator service with quality test | Built and tested, not deployed |
| Skill: rules, language settings, storage, word filter, administration | Built and tested, not released |
| Bot integration: `/say`, **Translate**, **My Language**, channel | [PR 886](https://github.com/Duy-Phan96/GamerHQ/pull/886) against `develop`, in review |
| Test on Staging with two accounts | [Script](docs/STAGING.md) ready, waits for the bot integration and the owner |
| Release for Production | Only after the owner's approval |

## Later

- **AI behind the translator** (owner idea 2026-12-25): better with slang. The API stays the
  same, so Skill and bot do not change. Open: an own model needs much more memory, an outside
  service costs money and sees the texts.
- Let native speakers check the glossary, and extend it with real mistakes members report.
