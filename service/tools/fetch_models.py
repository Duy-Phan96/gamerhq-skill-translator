"""Download every model of models.lock.json and refuse any file with another checksum.

Used while the image is built:  python tools/fetch_models.py TARGET [de-en en-de ...]
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

LOCK = Path(__file__).resolve().parents[1] / "models.lock.json"


def download(url, attempts=4):
    for attempt in range(attempts):
        try:
            with urlopen(url, timeout=120) as response:
                return response.read()
        except OSError:
            if attempt == attempts - 1:
                raise
            time.sleep(2 ** attempt)


def fetch(base, target, pair, role, entry):
    content = download(f"{base}/{entry['path']}")
    if hashlib.sha256(content).hexdigest() != entry["sha256"]:
        raise SystemExit(f"Checksum mismatch: {pair} {role}")
    path = target / pair / f"{role}.gz"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def main():
    target, wanted = Path(sys.argv[1]), sys.argv[2:]
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    pairs = wanted or list(lock["directions"])
    with ThreadPoolExecutor(8) as pool:
        for job in [pool.submit(fetch, lock["baseUrl"], target, pair, role, entry)
                    for pair in pairs for role, entry in lock["directions"][pair]["files"].items()]:
            job.result()
    print(f"{len(pairs)} directions verified")


if __name__ == "__main__":
    main()
