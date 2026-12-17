"""SampleSieve: error-bounded numeric approximation with exact event masks.

The import path remains `semtrace` for compatibility with the 0.2.x series.
"""
from .core import (
    EncodedStream, Predicate, decode_numeric, encode, from_bytes,
    query_mask, to_bytes, verify,
)
__all__ = ["EncodedStream", "Predicate", "decode_numeric", "encode", "from_bytes", "query_mask", "to_bytes", "verify"]
