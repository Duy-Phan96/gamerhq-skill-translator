"""Rebuild models.lock.json from Mozilla's released Firefox translation models.

Run by a developer, never by the running service:
    python tools/update_models.py [--keep DIRECTORY]

Every file is downloaded once. The lock stores the SHA-256 of the compressed file, and a
model is accepted only if its content matches the hash Mozilla publishes.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

BASE_URL = "https://storage.googleapis.com/moz-fx-translations-data--303e-prod-translations-data"
LOCK = Path(__file__).resolve().parents[1] / "models.lock.json"
# A smaller model wins unless the bigger one is clearly better (COMET on flores200-plus).
CLEARLY_BETTER = 0.005
SIZE_ORDER = {"base": 0, "base-memory": 1, "tiny": 2}


def comet(model):
    return ((model.get("metrics") or {}).get("flores200-plus") or {}).get("comet22") or 0.0


def released(models):
    """All release values count: Release, Release Desktop, Release Android."""
    return [m for m in models if str(m.get("releaseStatus") or "").startswith("Release")]


def choose(models):
    best = max(comet(m) for m in models)
    close = [m for m in models if comet(m) >= best - CLEARLY_BETTER]
    return max(close, key=lambda m: (SIZE_ORDER.get(m.get("architecture"), 0), comet(m)))


def select(catalogue):
    picked = {pair: choose(found) for pair, models in catalogue["models"].items() if (found := released(models))}
    languages = sorted(pair[:-3] for pair in picked if pair.endswith("-en") and f"en-{pair[:-3]}" in picked)
    return {pair: picked[pair] for code in languages for pair in (f"{code}-en", f"en-{code}")}


def lock_model(pair, model, keep):
    files = {}
    for role, entry in sorted(model["files"].items()):
        with urlopen(f"{BASE_URL}/{entry['path']}", timeout=120) as response:
            packed = response.read()
        content = gzip.decompress(packed)
        published = entry.get("uncompressedHash")
        if published and hashlib.sha256(content).hexdigest() != published:
            raise SystemExit(f"{pair}: {role} does not match the hash published by Mozilla")
        if role == "model" and not published:
            raise SystemExit(f"{pair}: Mozilla publishes no hash for the model")
        files[role] = {"path": entry["path"], "sha256": hashlib.sha256(packed).hexdigest(), "size": len(packed)}
        if keep:
            target = keep / pair / f"{role}.gz"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(packed)
    return pair, {"architecture": model.get("architecture"), "files": files}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep", type=Path, help="also store the files here, in the layout of the image")
    arguments = parser.parse_args()
    with urlopen(f"{BASE_URL}/db/models.json", timeout=60) as response:
        catalogue = json.load(response)
    selected = select(catalogue)
    with ThreadPoolExecutor(8) as pool:
        directions = dict(pool.map(lambda item: lock_model(*item, arguments.keep), selected.items()))
    lock = {"generated": catalogue.get("generated"), "baseUrl": BASE_URL, "directions": dict(sorted(directions.items()))}
    LOCK.write_text(json.dumps(lock, indent=1) + "\n", encoding="utf-8")
    total = sum(f["size"] for d in directions.values() for f in d["files"].values())
    print(f"{len(directions)} directions, {total / 1e6:.0f} MB compressed")


if __name__ == "__main__":
    main()
