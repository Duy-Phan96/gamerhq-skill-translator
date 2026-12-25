# Translation quality

Checked by hand on 2026-12-25 with German, Vietnamese, Spanish, French and Turkish. The
judgement comes from an AI reviewer, not from native speakers.

- **135 sentences** (75 to English, 12 into each language) were used to build the glossary.
- **120 other sentences** (60 to English, 12 into each language) were translated afterwards,
  before the glossary was changed because of them. About 100 kept their meaning. The mistakes
  were mostly gaming words: "tank" became an armoured vehicle, "skin" became human skin,
  "cascos" became helmets instead of headphones. Those words were then added.

Good: questions, plans, times, requests for players. Weak: slang, very short texts, jokes,
Vietnamese without accents, polite forms (German often says "Sie").

Example without and with the glossary:

| Text | Without | With |
| --- | --- | --- |
| Ich bin afk, bis gleich. | I'm fucked, until the same. | I'm afk, until later. |
| Thằng kia hack rồi. | That guy's hacked. | That guy is cheating. |
| Buena partida a todos. | Good departure to everyone. | Nice game to everyone. |
| We need two more for the raid. (German) | … für die Razzia. | … für den Raid. |

**Language detection:** of 101 test sentences, all were recognised when the member had chosen
their language. Without a choice short texts are often unclear, and the bot has to ask.

## Glossary

One file per language in `service/glossary/`, named by its code:

- `keep`: words that stay exactly as typed. `all.json` holds those for every language.
- `before`: slang and its plain wording, applied to texts **written in** that language.
- `after`: `[English word, wrong translation, right translation]`, applied to texts translated
  **into** that language, only if the English text has that word. The second value is a
  regular expression.

A new word needs no code change. Avoid words with an ordinary meaning, for example "ne" in
German is both "a" and "no".
