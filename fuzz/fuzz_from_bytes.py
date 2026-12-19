"""Atheris target for the SampleSieve binary-container parser.

Run: python -m pip install -e ".[fuzz]"
     python fuzz/fuzz_from_bytes.py -runs=10000
"""
from __future__ import annotations

import struct
import sys
import tempfile
import zlib
from pathlib import Path

import atheris

with atheris.instrument_imports():
    from semtrace import from_bytes, to_bytes


def TestOneInput(data: bytes) -> None:
    try:
        stream = from_bytes(data)
    except ValueError:
        return

    # Any accepted input must serialize and parse again without changing
    # the validated semantic object.
    reparsed = from_bytes(to_bytes(stream))
    if reparsed != stream:
        raise AssertionError("parser round-trip changed an accepted stream")


def _write_seed_corpus(directory: str) -> None:
    # Minimal valid empty stream gives the mutator a structurally valid seed.
    metadata = b"[]"
    body = (
        struct.pack(">4sQIdII", b"STC1", 0, 0, 0.0, len(metadata), 0)
        + metadata
    )
    seed = body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)
    Path(directory, "valid-empty.stc").write_bytes(seed)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="samplesieve-fuzz-") as corpus:
        _write_seed_corpus(corpus)
        atheris.Setup([sys.argv[0], corpus, *sys.argv[1:]], TestOneInput)
        atheris.Fuzz()
