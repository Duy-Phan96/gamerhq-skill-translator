"""Internal HTTP API. Contract: docs/SERVICE_API.md. Texts are never logged."""
from __future__ import annotations

import asyncio
import json
import logging
import os
from contextlib import suppress
from pathlib import Path

from aiohttp import web

from .languages import ENGLISH, Detector, canonical, fasttext_predict, supported
from .pool import Busy, EngineFailed, Pool
from .text import Glossary, translate_lines

ROOT = Path(__file__).resolve().parents[1]
MAX_CHARACTERS = 2000
MAX_BODY = 32 * 1024
log = logging.getLogger("translator")


class Rejected(Exception):
    def __init__(self, status, code):
        super().__init__(code)
        self.status, self.code = status, code


class Translator:
    """The engine behind the API. Another engine only has to offer languages, detect and translate."""

    def __init__(self, languages, detector, glossary, pool):
        self.languages, self.detector, self.glossary, self.pool = languages, detector, glossary, pool

    async def translate(self, text, source, target):
        """Every direction has English on one side; anything else goes through English."""
        if source == target:
            return text
        for start, end in ((source, target),) if ENGLISH in (source, target) else ((source, ENGLISH), (ENGLISH, target)):
            text = await self.pool.run(f"{start}-{end}", translate_lines(text, start, end, self.glossary))
        return text


def _language(translator, value, field):
    code = canonical(value) if isinstance(value, str) else None
    if code not in translator.languages:
        raise Rejected(422, f"unknown_{field}")
    return code


async def translate(request):
    translator = request.app[TRANSLATOR]
    try:
        payload = json.loads(await request.read())
    except ValueError:
        raise Rejected(400, "invalid_json") from None
    if not isinstance(payload, dict) or not isinstance(payload.get("text"), str) or not payload["text"].strip():
        raise Rejected(400, "text_required")
    text = payload["text"]
    if len(text) > MAX_CHARACTERS:
        raise Rejected(413, "text_too_long")
    target = _language(translator, payload.get("target"), "target")
    if payload.get("source") is not None:
        source = _language(translator, payload["source"], "source")
    else:
        hint = None if payload.get("hint") is None else _language(translator, payload["hint"], "hint")
        source = translator.detector.detect(text, hint)
        if source is None:
            raise Rejected(422, "language_unclear")
    return web.json_response({"text": await translator.translate(text, source, target),
                              "source": source, "target": target})


async def languages(request):
    return web.json_response({"languages": sorted(request.app[TRANSLATOR].languages)})


async def health(request):
    pool = request.app[TRANSLATOR].pool
    return web.json_response({"status": "ok", "languages": len(request.app[TRANSLATOR].languages),
                              "loaded": pool.loaded, "waiting": pool.waiting})


@web.middleware
async def errors(request, handler):
    try:
        return await handler(request)
    except Rejected as error:
        return web.json_response({"error": error.code}, status=error.status)
    except Busy:
        return web.json_response({"error": "busy"}, status=503, headers={"Retry-After": "5"})
    except EngineFailed as error:
        log.warning("engine failed: %s", error)
        return web.json_response({"error": "engine_failed"}, status=502)


TRANSLATOR = web.AppKey("translator", Translator)


async def _idle_loop(app):
    async def loop():
        while True:
            await asyncio.sleep(30)
            await app[TRANSLATOR].pool.end_idle()
    task = asyncio.create_task(loop())
    yield
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task
    await app[TRANSLATOR].pool.close()


def create_app(translator):
    app = web.Application(middlewares=[errors], client_max_size=MAX_BODY)
    app[TRANSLATOR] = translator
    app.cleanup_ctx.append(_idle_loop)
    app.router.add_get("/health", health)
    app.router.add_get("/v1/languages", languages)
    app.router.add_post("/v1/translate", translate)
    return app


async def build():
    models = Path(os.environ.get("TRANSLATOR_MODELS", ROOT / "models"))
    present = {p.name for p in models.iterdir() if p.is_dir()}
    codes = supported(present)
    detector = Detector(fasttext_predict(os.environ.get("TRANSLATOR_DETECTOR", ROOT / "lid.176.ftz")), codes)
    lock = json.loads((ROOT / "models.lock.json").read_text(encoding="utf-8"))
    memory = {pair: entry["memoryMB"] for pair, entry in lock["directions"].items()}
    pool = Pool(models, memory=memory, budget_mb=int(os.environ.get("TRANSLATOR_BUDGET_MB", "700")),
                idle_seconds=int(os.environ.get("TRANSLATOR_IDLE_SECONDS", "600")))
    log.info("%d languages available", len(codes))
    return create_app(Translator(codes, detector, Glossary(ROOT / "glossary"), pool))


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    # No access log: it would only repeat the health checks.
    web.run_app(build(), host="0.0.0.0", port=int(os.environ.get("TRANSLATOR_PORT", "8080")), access_log=None,
                print=None)


if __name__ == "__main__":
    main()
