import logging

import pytest
from aiohttp.test_utils import TestClient, TestServer

from translator.languages import Detector
from translator.pool import Busy, EngineFailed
from translator.server import MAX_CHARACTERS, Translator, create_app
from translator.text import Glossary


class FakePool:
    loaded, waiting, error = ["de-en"], 0, None

    def __init__(self):
        self.directions = []

    async def run(self, direction, steps):
        if self.error:
            raise self.error
        self.directions.append(direction)
        try:
            steps.send([f"{direction}({t})" for t in steps.send(None)])
        except StopIteration as result:
            return result.value

    async def end_idle(self):
        pass

    async def close(self):
        pass


@pytest.fixture
async def client(tmp_path):
    languages = frozenset({"en", "de", "vi"})
    detector = Detector(lambda text: [("de", 0.9)], languages)
    pool = FakePool()
    async with TestClient(TestServer(create_app(Translator(languages, detector, Glossary(tmp_path), pool)))) as c:
        c.pool = pool
        yield c


async def post(client, **payload):
    response = await client.post("/v1/translate", json=payload)
    return response.status, await response.json()


async def test_detects_and_translates(client):
    assert await post(client, text="Hat heute jemand Lust?", target="en") == (
        200, {"text": "de-en(Hat heute jemand Lust?)", "source": "de", "target": "en"})


async def test_goes_through_english_and_skips_equal_languages(client):
    assert (await post(client, text="Hallo", source="de", target="vi"))[1]["text"] == "en-vi(de-en(Hallo))"
    client.pool.directions.clear()
    assert (await post(client, text="Hallo", source="de", target="de"))[1]["text"] == "Hallo"
    assert client.pool.directions == []


@pytest.mark.parametrize("payload, status, code", [
    ({"text": " ", "target": "en"}, 400, "text_required"),
    ({"text": 5, "target": "en"}, 400, "text_required"),
    ({"text": "x" * (MAX_CHARACTERS + 1), "target": "en"}, 413, "text_too_long"),
    ({"text": "x", "target": "xx"}, 422, "unknown_target"),
    ({"text": "x", "target": ["en"]}, 422, "unknown_target"),
    ({"text": "x", "target": "en", "source": "../x"}, 422, "unknown_source"),
    ({"text": "x", "target": "en", "hint": "xx"}, 422, "unknown_hint"),
    ({"text": "jo", "target": "en"}, 422, "language_unclear"),
])
async def test_refuses_bad_requests(client, payload, status, code):
    assert await post(client, **payload) == (status, {"error": code})


async def test_refuses_invalid_json(client):
    for body in (b"{", b"[]", b"\xff"):
        assert (await client.post("/v1/translate", data=body)).status == 400


@pytest.mark.parametrize("error, status, code", [(Busy(), 503, "busy"), (EngineFailed("x"), 502, "engine_failed")])
async def test_engine_problems_have_their_own_codes(client, error, status, code):
    client.pool.error = error
    assert await post(client, text="Hallo", source="de", target="en") == (status, {"error": code})


async def test_no_texts_in_logs(client, caplog):
    caplog.set_level(logging.DEBUG)
    await post(client, text="GeheimerSatz", source="de", target="en")
    client.pool.error = EngineFailed("no answer in time")
    await post(client, text="GeheimerSatz", source="de", target="en")
    assert "GeheimerSatz" not in caplog.text


async def test_health_and_languages(client):
    assert (await (await client.get("/health")).json())["status"] == "ok"
    assert await (await client.get("/v1/languages")).json() == {"languages": ["de", "en", "vi"]}
