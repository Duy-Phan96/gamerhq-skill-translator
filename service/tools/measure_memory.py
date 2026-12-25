"""Measure the peak memory of every direction and store it in models.lock.json.

    python tools/measure_memory.py MODELS_DIRECTORY     (Linux, with the engine installed)
"""
from __future__ import annotations

import asyncio
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from translator.pool import Worker  # noqa: E402

LOCK = Path(__file__).resolve().parents[1] / "models.lock.json"
TEXT = "I think we should play the new map tonight. " * 45  # the longest text the API accepts


async def measure(pair, folder, places):
    async with places:
        worker = await Worker.start(pair, folder, 60)
        await worker.translate(["Hello there my friend"], 60)
        await worker.translate([TEXT], 60)
        status = Path(f"/proc/{worker.process.pid}/status").read_text()
        await worker.stop()
        return pair, int(re.search(r"VmHWM:\s+(\d+)", status)[1]) // 1024 + 1


async def main():
    models, lock, places = Path(sys.argv[1]), json.loads(LOCK.read_text(encoding="utf-8")), asyncio.Semaphore(4)
    results = await asyncio.gather(*(measure(pair, models / pair, places) for pair in lock["directions"]))
    for pair, megabytes in results:
        lock["directions"][pair]["memoryMB"] = megabytes
    LOCK.write_text(json.dumps(lock, indent=1) + "\n", encoding="utf-8")
    values = sorted(megabytes for _, megabytes in results)
    print(f"smallest {values[0]} MB, median {values[len(values) // 2]} MB, largest {values[-1]} MB")


if __name__ == "__main__":
    asyncio.run(main())
