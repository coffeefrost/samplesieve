"""Pull-based finite chunking over the existing SampleSieve batch encoder.

This helper bounds the source-sample buffer per yielded chunk. It is not a
timestamped ingestion pipeline, durable sink, or restart/recovery protocol.
"""
from __future__ import annotations

from typing import Iterable, Iterator

from .core import (
    _MAX_PREDICATES,
    _MAX_SAMPLES,
    _check_mask_budget,
    _normalize_sample,
    EncodedStream,
    Predicate,
    encode,
)


class ChunkInputError(ValueError):
    """Invalid source sample; exposes the valid buffered prefix and rejected value."""

    def __init__(
        self,
        message: str,
        *,
        pending_samples: tuple[float, ...],
        rejected_value: object,
    ) -> None:
        super().__init__(message)
        self.pending_samples = pending_samples
        self.rejected_value = rejected_value


class ChunkSourceError(RuntimeError):
    """Source iterator failed; exposes samples consumed but not yet emitted."""

    def __init__(self, message: str, *, pending_samples: tuple[float, ...]) -> None:
        super().__init__(message)
        self.pending_samples = pending_samples


class ChunkEncodingError(RuntimeError):
    """Chunk encoding failed; exposes the complete uncommitted input chunk."""

    def __init__(self, message: str, *, pending_samples: tuple[float, ...]) -> None:
        super().__init__(message)
        self.pending_samples = pending_samples


def _encode_chunk(
    chunk: list[float],
    predicates: tuple[Predicate, ...],
    tolerance: float,
) -> EncodedStream:
    try:
        return encode(chunk, predicates, tolerance)
    except Exception as exc:
        raise ChunkEncodingError(
            "chunk encoding failed; inspect pending_samples before retrying",
            pending_samples=tuple(chunk),
        ) from exc


def iter_encode_chunks(
    values: Iterable[float],
    predicates: Iterable[Predicate] = (),
    tolerance: float = 0.0,
    *,
    max_samples: int = 1024,
) -> Iterator[EncodedStream]:
    """Yield independently encoded chunks without reading ahead.

    Each result contains at most max_samples samples and uses the same
    finite-batch encoder, numeric error bound, and exact registered predicate
    masks as semtrace.encode.

    The iterator is pull-based: it does not request samples for the next chunk
    until the consumer asks for the next result. Empty input yields no chunks.
    Invalid samples raise ChunkInputError and retain the valid pending prefix
    plus the rejected value. Source and encoding failures raise ChunkSourceError
    or ChunkEncodingError with pending_samples attached for explicit recovery.
    An incomplete final chunk is never yielded as a successful encoded result.

    This bounds the input-sample buffer, not total process RSS or memory held
    by results retained by the caller. The consumer owns persistence,
    sequencing, acknowledgements, and retry/recovery behavior. Chunk-local
    sample indices restart at zero, and no interpolation crosses boundaries.
    """
    if (
        isinstance(max_samples, bool)
        or not isinstance(max_samples, int)
        or not 1 <= max_samples <= _MAX_SAMPLES
    ):
        raise ValueError(
            f"max_samples must be an integer between 1 and {_MAX_SAMPLES}"
        )

    predicate_list: list[Predicate] = []
    for predicate in predicates:
        if len(predicate_list) >= _MAX_PREDICATES:
            raise ValueError(
                f"predicate count exceeds maximum {_MAX_PREDICATES}"
            )
        predicate_list.append(predicate)
    predicate_tuple = tuple(predicate_list)

    # Validate configuration even when the source is empty, and reject a
    # chunk/predicate combination that could exceed the decoder's mask budget.
    encode((), predicate_tuple, tolerance)
    _check_mask_budget(max_samples, len(predicate_tuple))

    chunk: list[float] = []
    source = iter(values)
    while True:
        try:
            value = next(source)
        except StopIteration:
            break
        except Exception as exc:
            if chunk:
                raise ChunkSourceError(
                    "sample source failed; inspect pending_samples before retrying",
                    pending_samples=tuple(chunk),
                ) from exc
            raise

        try:
            normalized = _normalize_sample(value)
        except ValueError as exc:
            raise ChunkInputError(
                str(exc),
                pending_samples=tuple(chunk),
                rejected_value=value,
            ) from exc

        chunk.append(normalized)
        if len(chunk) == max_samples:
            encoded = _encode_chunk(chunk, predicate_tuple, tolerance)
            chunk = []
            yield encoded

    if chunk:
        yield _encode_chunk(chunk, predicate_tuple, tolerance)
