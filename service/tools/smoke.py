"""Check a running translator with the real engine and all models.

    python tools/smoke.py [http://127.0.0.1:8080]
"""
from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080"
EMOJI = "<:pog:123456789012345678>"


def call(path, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    try:
        with urlopen(Request(BASE + path, data, {"Content-Type": "application/json"}), timeout=60) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, json.load(error)


def main():
    for _ in range(30):
        try:
            call("/health")
            break
        except OSError:
            time.sleep(1)
    languages = [code for code in call("/v1/languages")[1]["languages"] if code != "en"]
    for code in languages:
        for source, target in (("en", code), (code, "en")):
            text = f"Good evening {EMOJI}"
            status, answer = call("/v1/translate", {"text": text, "source": source, "target": target})
            if status != 200 or EMOJI not in answer["text"]:
                raise SystemExit(f"{source}-{target}: {status} {answer}")
    print(f"{len(languages)} languages work in both directions")

    # More directions at once than fit into memory: everybody gets an answer, or a clear "busy".
    jobs = [{"text": "Hello my friend, how are you?", "source": "en", "target": c} for c in languages[:6]] * 8
    started = time.monotonic()
    with ThreadPoolExecutor(24) as pool:
        states = [status for status, _ in pool.map(lambda job: call("/v1/translate", job), jobs)]
    print(f"{len(jobs)} parallel requests in {time.monotonic() - started:.1f} s:",
          {status: states.count(status) for status in sorted(set(states))})
    if not set(states) <= {200, 503} or 200 not in states:
        raise SystemExit("unexpected answers under load")


if __name__ == "__main__":
    main()
