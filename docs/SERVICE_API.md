# Translator service API

Internal HTTP API on port 8080. No login, so it must only be reachable from the bot's
Docker network and never have a published port.

## `POST /v1/translate`

```json
{"text": "Hat heute jemand Lust?", "target": "en", "hint": "de"}
```

| Field | Meaning |
| --- | --- |
| `text` | 1 to 2,000 characters. Line breaks, mentions, emojis, links and code stay as they are |
| `target` | Language code from `/v1/languages` |
| `source` | Optional. Without it the language is detected |
| `hint` | Optional: the language the member chose. Decides when the text is short or unclear |

Answer: `{"text": "Does anyone want to today?", "source": "de", "target": "en"}`.
The same language on both sides returns the text unchanged. Two other languages go through English.

| Status | `error` | What the caller does |
| --- | --- | --- |
| 400 | `invalid_json`, `text_required` | Bug in the caller |
| 413 | `text_too_long` | Bug in the caller, check the length before |
| 422 | `unknown_source`, `unknown_target`, `unknown_hint` | Bug in the caller |
| 422 | `language_unclear` | Ask the member for their language, then send it as `source` or `hint` |
| 502 | `engine_failed` | Try once more, then tell the member |
| 503 | `busy` | Tell the member to try again in a moment |

A caller should wait at most 30 seconds.

## `GET /v1/languages`

`{"languages": ["af", "ar", …]}`, including `en`.

## `GET /health`

`{"status": "ok", "languages": 54, "loaded": ["de-en"], "waiting": 0}`

## Settings (environment)

| Name | Default | Meaning |
| --- | --- | --- |
| `TRANSLATOR_BUDGET_MB` | 700 | Memory for loaded directions. Container limit = this + about 70 MB |
| `TRANSLATOR_IDLE_SECONDS` | 600 | A direction nobody uses for this long is ended |
| `TRANSLATOR_PORT` | 8080 | |

## Another engine later

The bot and the Skill know only this API. An AI model can replace the class `Translator` in
`service/translator/server.py` without changing them.
