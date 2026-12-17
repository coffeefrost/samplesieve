"""SemTrace: approximate numeric traces with exact registered decisions."""
from .core import (
    EncodedStream, Predicate, decode_numeric, encode, from_bytes,
    query_mask, to_bytes, verify,
)

__all__ = [
    "EncodedStream", "Predicate", "decode_numeric", "encode", "from_bytes",
    "query_mask", "to_bytes", "verify",
]
