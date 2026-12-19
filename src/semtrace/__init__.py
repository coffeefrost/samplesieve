"""SampleSieve: error-bounded numeric approximation with exact event masks.

The import path remains `semtrace` for compatibility with the 0.2.x series.
"""
from .core import (
    EncodedStream, Predicate, decode_numeric, encode, from_bytes,
    query_mask, to_bytes, verify,
)
from .streaming import (
    ChunkEncodingError,
    ChunkInputError,
    ChunkSourceError,
    OnlineEncodingError,
    OnlineInputError,
    OnlineSegment,
    OnlineSourceError,
    decode_online_segment,
    iter_encode_chunks,
    iter_encode_online,
    verify_online_segment,
)
from .journal import (
    ChunkJournal,
    IncompleteJournalError,
    JournalCorruptionError,
    JournalLockError,
    JournalError,
    JournalRecord,
    JournalWriteError,
    iter_journal_records,
)

__all__ = [
    "EncodedStream",
    "Predicate",
    "decode_numeric",
    "encode",
    "from_bytes",
    "query_mask",
    "to_bytes",
    "verify",
    "iter_encode_chunks",
    "ChunkInputError",
    "ChunkSourceError",
    "ChunkEncodingError",
    "OnlineSegment",
    "iter_encode_online",
    "decode_online_segment",
    "verify_online_segment",
    "OnlineInputError",
    "OnlineSourceError",
    "OnlineEncodingError",
    "ChunkJournal",
    "JournalRecord",
    "JournalError",
    "JournalCorruptionError",
    "JournalLockError",
    "IncompleteJournalError",
    "JournalWriteError",
    "iter_journal_records",
]
