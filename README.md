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
| Skill (rules, language settings, storage, filter) | this repository | Next |
| Command, buttons and channel | [GamerHQ](https://github.com/Duy-Phan96/GamerHQ), own PR against `develop` | After the Skill |

See [roadmap](ROADMAP.md) and [changelog](CHANGELOG.md).

## Translator service

An own container with Mozilla's Firefox translation models and the Bergamot engine.
53 languages to English and back. It needs no graphics card and no internet access.

| | |
| --- | --- |
| Memory limit | 768 MB. Usually two directions are loaded, others replace them in about 0.3 seconds |
| Speed | 5 to 15 ms per sentence once a direction is loaded |
| Image | about 2.7 GB, all models included and checked with SHA-256 |
| Texts | never stored and never logged |

- [API](docs/SERVICE_API.md)
- [Quality test and glossary](docs/QUALITY.md)
- [Licenses of engine and models](service/THIRD_PARTY.md)

### Development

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
