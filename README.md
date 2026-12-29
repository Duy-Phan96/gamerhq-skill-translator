# GamerHQ Translator

One Discord channel where everybody writes and reads in their own language. Free, and
without an outside translation service.

- **Write:** `/say Tối nay có ai chơi không?` posts the text in English, with the name and picture of the member.
- **Read:** **Translate** under a message shows it in your language, only to you.
- **Language:** chosen once with **My Language**, changeable at any time.

## Parts

| Part | Where | State |
| --- | --- | --- |
| Translator service | [`service/`](service) | Built and tested, not deployed |
| Skill (rules, language settings, storage, filter) | [`gamerhq_skill_translator/`](gamerhq_skill_translator) | Built and tested, not released |
| Command, buttons and channel | [GamerHQ](https://github.com/Duy-Phan96/GamerHQ), [Translator channel](https://github.com/Duy-Phan96/GamerHQ/blob/develop/docs/TRANSLATOR.md) | Built |

See [roadmap](ROADMAP.md) and [changelog](CHANGELOG.md).

## Skill

**Skill ID:** `translator` · **Package:** `gamerhq-skill-translator` · **Version:** `0.1.0` · **Runtime API:** `1`

The Skill decides, the Host acts: the Host owns the command, the buttons and the channel and
calls the translator service. The Skill never sees Discord or the network.

| Contract `translator.….v1` | Called for | Purpose |
| --- | --- | --- |
| `check` | member | Before translating: channel, length, pause, filter. Returns the chosen language |
| `approve` | member | Before posting: filter for the English text, starts the pause |
| `record` | member | After posting: author and original |
| `read` | member | **Translate**: `choose_language`, `english`, `original` (with text) or `translate` |
| `member`, `set-language` | member | Language setting |
| `delete-request` | member | Author or moderator? |
| `languages` | Host | Languages for the lists, frequent ones first |
| `forget-messages`, `forget-member` | Host | A message was deleted, a member left |
| `status`, `get-config`, `update-config` | administrator | Settings, also through the Management UI Schema |

The Host checks who is an administrator or a moderator and passes the member as actor.

| Setting | Default |
| --- | --- |
| Channel | none, so nothing works until one is chosen |
| Characters per message | 500 |
| Seconds between two messages of one member | 10 |
| Days until original texts are deleted | 30 |
| Blocked words | none; a short list of slurs is built in |

**Stored per server** (Skill storage)

| Key | Content | Until |
| --- | --- | --- |
| `config.v1` | Settings | |
| `member.v1:<member>` | Chosen language | Changed, or the member leaves |
| `message.v1:<message>` | Author, language, original text, time | Message deleted, or the retention time is over |
| `author.v1:<message>` | Author and language, for deleting | Message deleted |

- **Capabilities:** `storage.skill`, `storage.atomic`, `scheduler.jobs` (one job, `translator.cleanup.v1`, daily 04:20 UTC), `audit.write` (settings changed, without content).
- **Events, public Skill APIs:** none.
- **Health:** `FAIL` invalid settings, `WARN` no channel, `PASS`.
- **Failures:** the pause between messages lives in memory and restarts with the bot. Everything else is stored at once.

## Translator service

An own container with Mozilla's Firefox translation models and the Bergamot engine.
53 languages to English and back. It needs no graphics card and no internet access.

| | |
| --- | --- |
| Memory limit | 768 MB. Usually two directions are loaded, others replace them in about 0.3 seconds |
| Speed | 5 to 15 ms per sentence once a direction is loaded |
| Image | about 2.7 GB, all models included and checked with SHA-256 |
| Texts | never stored and never logged |

- [Server: install, start, stop, remove](docs/SERVER.md)
- [API](docs/SERVICE_API.md)
- [Quality test and glossary](docs/QUALITY.md)
- [Licenses of engine and models](service/THIRD_PARTY.md)

### Development

Skill (Python 3.12): `pip install --require-hashes -r requirements-sdk.txt && pip install pytest -e . && python -m pytest -q`

Service (Python 3.10):

```bash
cd service
python3.10 -m venv .venv && . .venv/bin/activate
pip install --require-hashes -r requirements.lock
pip install pytest pytest-asyncio
python -m pytest -q
```

The tests need neither engine nor models. The workflow *Translator service* builds the real
image and tries every language under the limits of the server.

New models from Mozilla: `python tools/update_models.py --keep DIRECTORY`, then
`python tools/measure_memory.py DIRECTORY`, then review the change of `models.lock.json`.
