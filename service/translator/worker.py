"""One process per language direction: ending the process is the only way to get all of its RAM back.

Protocol: one JSON object per line on stdin and stdout. The process never logs texts.
"""
from __future__ import annotations

import gzip
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import types
from pathlib import Path

CONFIG = """
models: [{folder}/model.intgemm.alphas.bin]
vocabs: [{folder}/source.spm, {folder}/target.spm]
shortlist: [{folder}/lex.s2t.bin, false]
beam-size: 1
normalize: 1.0
word-penalty: 0
max-length-break: 128
mini-batch-words: 256
workspace: 32
max-length-factor: 2.0
skip-cost: true
cpu-threads: 0
quiet: true
quiet-translation: true
gemm-precision: int8shiftAlphaAll
alignment: soft
"""


def load_engine():
    """Load only the compiled engine.

    bergamot/__init__.py asks translatelocally.com for a model list on import. An empty
    parent package makes sure that code never runs.
    """
    folder = Path(importlib.util.find_spec("bergamot").submodule_search_locations[0])
    package = types.ModuleType("bergamot")
    package.__path__ = [str(folder)]
    sys.modules["bergamot"] = package
    from bergamot import _bergamot
    return _bergamot


def unpack(source: Path, target: Path):
    roles = {p.name[:-3] for p in source.glob("*.gz")}
    names = {"model": ["model.intgemm.alphas.bin"], "lexicalShortlist": ["lex.s2t.bin"],
             "vocab": ["source.spm", "target.spm"], "srcVocab": ["source.spm"], "trgVocab": ["target.spm"]}
    for role in roles:
        first, *others = names[role]
        with gzip.open(source / f"{role}.gz") as packed, open(target / first, "wb") as plain:
            shutil.copyfileobj(packed, plain, 256 * 1024)
        for other in others:
            (target / other).symlink_to(target / first)


def main():
    source = Path(sys.argv[1])
    # Only the protocol may use stdout; the engine's own output goes nowhere.
    replies = os.fdopen(os.dup(1), "w", encoding="utf-8")
    quiet = os.open(os.devnull, os.O_WRONLY)
    os.dup2(quiet, 1)
    os.dup2(quiet, 2)

    engine = load_engine()
    service = engine.Service(engine.ServiceConfig(numWorkers=1, logLevel="off"))
    with tempfile.TemporaryDirectory() as folder:
        unpack(source, Path(folder))
        model = service.modelFromConfig(CONFIG.format(folder=folder))
    options = engine.ResponseOptions()

    def reply(value):
        replies.write(json.dumps(value, ensure_ascii=False) + "\n")
        replies.flush()

    reply({"ready": True})
    for line in sys.stdin:
        texts = json.loads(line)["texts"]
        answers = service.translate(model, engine.VectorString(texts), options)
        reply({"texts": [answer.target.text for answer in answers]})


if __name__ == "__main__":
    main()
