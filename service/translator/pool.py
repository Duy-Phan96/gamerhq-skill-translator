"""Loads directions on demand within a fixed amount of memory and ends the ones nobody uses."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
import time
from collections import OrderedDict
from pathlib import Path

log = logging.getLogger("translator")
WORKER = Path(__file__).with_name("worker.py")
# glibc keeps freed memory by default; returning it saves about 40 MB per process.
SPARE_MEMORY = {"MALLOC_ARENA_MAX": "1", "MALLOC_TRIM_THRESHOLD_": "65536", "MALLOC_MMAP_THRESHOLD_": "65536"}
# For a direction nobody has measured: more than the largest known one.
UNKNOWN_MB = 450


class Busy(Exception):
    """The queue is full or the wait took too long."""


class EngineFailed(Exception):
    """A worker did not start, died or did not answer in time."""


class Worker:
    def __init__(self, direction, process):
        self.direction = direction
        self.process = process
        self.lock = asyncio.Lock()
        self.users = 0
        self.used_at = time.monotonic()

    @property
    def alive(self):
        return self.process.returncode is None

    @classmethod
    async def start(cls, direction, folder, timeout):
        process = await asyncio.create_subprocess_exec(
            sys.executable, str(WORKER), str(folder), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            limit=1024 * 1024, env={**os.environ, **SPARE_MEMORY})
        worker = cls(direction, process)
        try:
            await worker._read(timeout)
        except BaseException:
            await worker.stop()
            raise
        return worker

    async def translate(self, texts, timeout):
        async with self.lock:
            try:
                self.process.stdin.write(json.dumps({"texts": texts}, ensure_ascii=False).encode() + b"\n")
                await self.process.stdin.drain()
                return (await self._read(timeout))["texts"]
            except BaseException as error:
                # After a missed answer the pipe is out of step: never use this process again.
                self.kill()
                if isinstance(error, OSError):
                    raise EngineFailed("worker is gone") from error
                raise

    async def _read(self, timeout):
        try:
            line = await asyncio.wait_for(self.process.stdout.readline(), timeout)
        except asyncio.TimeoutError as error:
            raise EngineFailed("no answer in time") from error
        if not line:
            raise EngineFailed("worker ended")
        return json.loads(line)

    def kill(self):
        if self.alive:
            try:
                self.process.kill()
            except ProcessLookupError:
                pass

    async def stop(self):
        self.kill()
        await self.process.wait()


class Pool:
    def __init__(self, models, *, memory, budget_mb=700, max_waiting=40, idle_seconds=600, wait_timeout=15.0,
                 start_timeout=15.0, answer_timeout=10.0, start=Worker.start):
        self._models = Path(models)
        self._memory = memory  # megabytes per direction, from the lock file
        self._budget_mb = budget_mb
        self._max_waiting = max_waiting
        self._idle_seconds = idle_seconds
        self._wait_timeout = wait_timeout
        self._start_timeout = start_timeout
        self._answer_timeout = answer_timeout
        self._start = start
        self._workers: OrderedDict[str, Worker] = OrderedDict()  # least recently used first
        self._changed = asyncio.Condition()
        self._waiting = 0

    @property
    def loaded(self):
        return [w.direction for w in self._workers.values() if w.alive]

    @property
    def waiting(self):
        return self._waiting

    async def run(self, direction, steps):
        """Drive a translate_lines() generator with the worker of this direction."""
        if self._waiting >= self._max_waiting:
            raise Busy("queue is full")
        self._waiting += 1
        try:
            worker = await self._acquire(direction)
        finally:
            self._waiting -= 1
        try:
            answers = None
            while True:
                try:
                    texts = steps.send(answers)
                except StopIteration as result:
                    return result.value
                answers = await worker.translate(texts, self._answer_timeout)
        finally:
            worker.users -= 1
            worker.used_at = time.monotonic()
            async with self._changed:
                self._changed.notify_all()

    async def _acquire(self, direction):
        deadline = time.monotonic() + self._wait_timeout
        async with self._changed:
            while True:
                worker = self._workers.get(direction)
                if worker is not None and worker.alive:
                    break
                if worker is not None and worker.users:
                    # A dead process still has users that are about to notice.
                    pass
                else:
                    self._workers.pop(direction, None)
                    if await self._make_room(direction):
                        # Loading takes about 0.2 seconds; holding the lock keeps the limit exact.
                        worker = await self._start(direction, self._models / direction, self._start_timeout)
                        self._workers[direction] = worker
                        log.info("loaded %s (%d in memory)", direction, len(self._workers))
                        break
                try:
                    await asyncio.wait_for(self._changed.wait(), deadline - time.monotonic())
                except asyncio.TimeoutError as error:
                    raise Busy("no free place in time") from error
            worker.users += 1
            self._workers.move_to_end(direction)
            return worker

    def _needs(self, direction):
        return self._memory.get(direction, UNKNOWN_MB)

    async def _make_room(self, direction):
        """End unused directions until this one fits. One direction alone may always run."""
        while self._workers and sum(map(self._needs, self._workers)) + self._needs(direction) > self._budget_mb:
            free = next((w for w in self._workers.values() if not w.users), None)
            if free is None:
                return False
            await self._end(free)
        return True

    async def _end(self, worker):
        del self._workers[worker.direction]
        await worker.stop()
        log.info("ended %s", worker.direction)

    async def end_idle(self):
        async with self._changed:
            limit = time.monotonic() - self._idle_seconds
            for worker in [w for w in self._workers.values() if not w.users and (w.used_at < limit or not w.alive)]:
                await self._end(worker)
            self._changed.notify_all()

    async def close(self):
        async with self._changed:
            for worker in list(self._workers.values()):
                await self._end(worker)
