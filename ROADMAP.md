# Roadmap

_Last updated: 2026-12-29_

| Step | State |
| --- | --- |
| Translator service with quality test | Built, runs on Staging |
| Skill: rules, language settings, storage, word filter, administration | 0.1.0 |
| Bot integration: `/say`, **Translate**, **My Language**, channel | Merged, part of GamerHQ since RC72, off by default |
| Test on Staging | Passed 2026-12-28. Not tested by hand: a second member account, moderators deleting messages of others |
| Release for Production | In preparation (owner 2026-12-29). Going live needs the owner's separate approval |

## Later

- **AI behind the translator** (owner idea 2026-12-25): better with slang. The API stays the
  same, so Skill and bot do not change. Open: an own model needs much more memory, an outside
  service costs money and sees the texts.
- Let native speakers check the glossary, and extend it with real mistakes members report.
