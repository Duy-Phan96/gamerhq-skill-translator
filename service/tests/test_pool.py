import asyncio

import pytest

from translator.pool import Busy, EngineFailed, Pool


PAIRS = ("de-en", "vi-en", "fr-en", "es-en", "tr-en")


class FakeWorker:
    def __init__(self, direction):
        self.direction, self.users, self.used_at, self.alive = direction, 0, 0.0, True
        self.gate = asyncio.Event()
        self.gate.set()

    async def translate(self, texts, timeout):
        await self.gate.wait()
        if not self.alive:
            raise EngineFailed("gone")
        return [f"{self.direction}:{t}" for t in texts]

    async def stop(self):
        self.alive = False


def steps(text):
    answers = yield [text]
    return answers[0]


@pytest.fixture
def started():
    return []


@pytest.fixture
def pool(started):
    async def start(direction, folder, timeout):
        started.append(FakeWorker(direction))
        return started[-1]
    return Pool("models", memory=dict.fromkeys(PAIRS, 100) | {"ja-en": 200}, budget_mb=200, max_waiting=2, wait_timeout=0.05, start=start)


async def test_a_loaded_direction_is_reused(pool, started):
    assert await pool.run("de-en", steps("a")) == "de-en:a"
    assert await pool.run("de-en", steps("b")) == "de-en:b"
    assert len(started) == 1


async def test_the_least_recently_used_direction_ends_first(pool, started):
    for direction in ("de-en", "vi-en", "de-en", "fr-en"):
        await pool.run(direction, steps("x"))
    assert sorted(pool.loaded) == ["de-en", "fr-en"]
    assert [w.alive for w in started] == [True, False, True]


async def test_busy_directions_are_never_ended(pool, started):
    for direction in ("de-en", "vi-en"):
        await pool.run(direction, steps("x"))
    for worker in started:
        worker.gate.clear()
    running = [asyncio.create_task(pool.run(d, steps("x"))) for d in ("de-en", "vi-en")]
    await asyncio.sleep(0)
    with pytest.raises(Busy):
        await pool.run("fr-en", steps("x"))
    assert len(started) == 2
    for worker in started:
        worker.gate.set()
    assert await asyncio.gather(*running) == ["de-en:x", "vi-en:x"]


async def test_a_waiting_request_gets_the_next_free_place(pool, started):
    for direction in ("de-en", "vi-en"):
        await pool.run(direction, steps("x"))
        started[-1].gate.clear()
    running = [asyncio.create_task(pool.run(d, steps("x"))) for d in ("de-en", "vi-en", "fr-en")]
    await asyncio.sleep(0.01)
    started[0].gate.set()
    assert await running[2] == "fr-en:x"
    started[1].gate.set()
    await asyncio.gather(*running)


async def test_a_full_queue_refuses_at_once(pool, started):
    for direction in ("de-en", "vi-en"):
        await pool.run(direction, steps("x"))
        started[-1].gate.clear()
    running = [asyncio.create_task(pool.run(d, steps("x"))) for d in ("de-en", "vi-en", "fr-en", "es-en")]
    await asyncio.sleep(0.01)
    assert pool.waiting == 2
    with pytest.raises(Busy, match="full"):
        await pool.run("tr-en", steps("x"))
    for worker in started:
        worker.gate.set()
    await asyncio.gather(*running, return_exceptions=True)


async def test_a_dead_worker_is_replaced(pool, started):
    await pool.run("de-en", steps("x"))
    started[0].alive = False
    assert await pool.run("de-en", steps("y")) == "de-en:y"
    assert len(started) == 2


async def test_idle_directions_end(pool, started):
    await pool.run("de-en", steps("x"))
    await pool.end_idle()
    assert pool.loaded == ["de-en"]
    started[0].used_at -= 10_000
    await pool.end_idle()
    assert pool.loaded == [] and not started[0].alive


async def test_a_large_direction_needs_the_place_of_two(pool, started):
    for direction in ("de-en", "vi-en", "ja-en"):
        await pool.run(direction, steps("x"))
    assert pool.loaded == ["ja-en"]


async def test_an_unmeasured_direction_still_runs_alone(pool):
    await pool.run("de-en", steps("x"))
    assert await pool.run("xx-en", steps("x")) == "xx-en:x"
    assert pool.loaded == ["xx-en"]
