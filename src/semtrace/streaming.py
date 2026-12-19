"""Pull-based finite chunking over the existing SampleSieve batch encoder.

This helper bounds the source-sample buffer per yielded chunk. It is not a
timestamped ingestion pipeline, durable sink, or restart/recovery protocol.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable, Iterator, Sequence

from .core import (
    _MAX_PREDICATES,
    _error_for_tolerance_check,
    _interpolate,
    _MAX_SAMPLES,
    _check_mask_budget,
    _normalize_sample,
    _is_finite_number,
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


_MAX_ONLINE_COMPARISONS = 50_000_000


@dataclass(frozen=True)
class OnlineSegment:
    """One finalized interval from the experimental bounded-state online encoder.

    Adjacent segments share exactly one endpoint sample for numeric continuity.
    Predicate masks do not repeat that shared boundary: mask_start_index
    identifies the first global sample represented by each stored mask.
    This object has no stable binary format and is not accepted by ChunkJournal.
    """

    start_index: int
    sample_count: int
    first_value: float
    last_value: float
    tolerance: float
    predicates: tuple[Predicate, ...]
    masks: tuple[tuple[str, tuple[bool, ...]], ...]
    mask_start_index: int

    @property
    def end_index(self) -> int:
        return self.start_index + self.sample_count - 1

    @property
    def anchors(self) -> tuple[tuple[int, float], ...]:
        if self.sample_count == 1:
            return ((0, self.first_value),)
        return (
            (0, self.first_value),
            (self.sample_count - 1, self.last_value),
        )


def _validate_online_segment(segment: OnlineSegment) -> None:
    if not isinstance(segment, OnlineSegment):
        raise TypeError("expected OnlineSegment")
    if (
        isinstance(segment.start_index, bool)
        or not isinstance(segment.start_index, int)
        or segment.start_index < 0
    ):
        raise ValueError("invalid online segment start index")
    if (
        isinstance(segment.sample_count, bool)
        or not isinstance(segment.sample_count, int)
        or not 1 <= segment.sample_count <= _MAX_SAMPLES
    ):
        raise ValueError("invalid online segment sample count")
    if not _is_finite_number(segment.first_value) or not _is_finite_number(segment.last_value):
        raise ValueError("online segment anchors must be finite")
    if segment.sample_count == 1 and segment.first_value != segment.last_value:
        raise ValueError("single-sample online segment must have one anchor value")
    if (
        isinstance(segment.mask_start_index, bool)
        or not isinstance(segment.mask_start_index, int)
        or segment.mask_start_index not in (
            segment.start_index,
            segment.start_index + 1,
        )
        or (segment.sample_count == 1 and segment.mask_start_index != segment.start_index)
    ):
        raise ValueError("invalid online segment mask start index")

    if not isinstance(segment.predicates, tuple):
        raise ValueError("online segment predicates must be a tuple")
    if len(segment.predicates) > _MAX_PREDICATES or any(
        not isinstance(predicate, Predicate) for predicate in segment.predicates
    ):
        raise ValueError("invalid online segment predicate metadata")
    # Reuse the v1 configuration validator without changing or serializing STC1.
    encode((), segment.predicates, segment.tolerance)
    names = tuple(predicate.name for predicate in segment.predicates)

    if not isinstance(segment.masks, tuple):
        raise ValueError("online segment masks must be a tuple")
    if tuple(name for name, _ in segment.masks) != names:
        raise ValueError("online segment predicate metadata and masks do not match")
    mask_length = segment.end_index - segment.mask_start_index + 1
    if any(
        not isinstance(mask, tuple)
        or len(mask) != mask_length
        or any(type(bit) is not bool for bit in mask)
        for _, mask in segment.masks
    ):
        raise ValueError("invalid online segment predicate mask")


def decode_online_segment(segment: OnlineSegment) -> list[float]:
    """Reconstruct one online segment using the exact v1 interpolation routine."""
    _validate_online_segment(segment)
    return _interpolate(segment.sample_count, segment.anchors)


def verify_online_segment(
    segment: OnlineSegment,
    original: Sequence[float],
) -> dict:
    """Verify sampled-point error and exact masks for one online segment.

    original includes both numeric boundary samples. Predicate masks for
    segments after the first start one sample after the shared left boundary,
    so each original mask bit is emitted exactly once across the stream.
    """
    _validate_online_segment(segment)
    if len(original) != segment.sample_count:
        raise ValueError("original length does not match online segment sample count")
    try:
        values = [_normalize_sample(value) for value in original]
    except ValueError as exc:
        raise ValueError("original values must all be finite numbers") from exc

    reconstructed = decode_online_segment(segment)
    max_error = max(
        (
            _error_for_tolerance_check(actual, approximate, segment.tolerance)
            for actual, approximate in zip(values, reconstructed)
        ),
        default=0.0,
    )
    anchors_ok = (
        values[0] == segment.first_value
        and values[-1] == segment.last_value
    )
    mask_offset = segment.mask_start_index - segment.start_index
    masks_by_name = dict(segment.masks)
    masks_exact = all(
        masks_by_name[predicate.name]
        == tuple(predicate.evaluate(value) for value in values[mask_offset:])
        for predicate in segment.predicates
    )
    bound_ok = max_error <= segment.tolerance
    return {
        "numeric_max_error": max_error,
        "numeric_bound_ok": bound_ok,
        "predicate_masks_exact": masks_exact,
        "anchors_exact": anchors_ok,
        "passed": bound_ok and masks_exact and anchors_ok,
    }


def _online_pending_masks(
    predicates: tuple[Predicate, ...],
    mask_buffers: list[list[bool]],
) -> tuple[tuple[str, tuple[bool, ...]], ...]:
    return tuple(
        (predicate.name, tuple(mask))
        for predicate, mask in zip(predicates, mask_buffers)
    )


def _make_online_segment(
    start_index: int,
    values: list[float],
    mask_buffers: list[list[bool]],
    predicates: tuple[Predicate, ...],
    tolerance: float,
    owns_start_mask: bool,
) -> OnlineSegment:
    return OnlineSegment(
        start_index=start_index,
        sample_count=len(values),
        first_value=values[0],
        last_value=values[-1],
        tolerance=tolerance,
        predicates=predicates,
        masks=_online_pending_masks(predicates, mask_buffers),
        mask_start_index=start_index + (0 if owns_start_mask else 1),
    )


class OnlineInputError(ValueError):
    """Invalid sample with the unfinished segment and rejected value attached."""

    def __init__(
        self,
        message: str,
        *,
        pending_samples: tuple[float, ...],
        pending_start_index: int,
        pending_masks: tuple[tuple[str, tuple[bool, ...]], ...],
        pending_mask_start_index: int,
        rejected_value: object,
    ) -> None:
        super().__init__(message)
        self.pending_samples = pending_samples
        self.pending_start_index = pending_start_index
        self.pending_masks = pending_masks
        self.pending_mask_start_index = pending_mask_start_index
        self.rejected_value = rejected_value


class OnlineSourceError(RuntimeError):
    """Source iterator failure with the unfinished segment attached."""

    def __init__(
        self,
        message: str,
        *,
        pending_samples: tuple[float, ...],
        pending_start_index: int,
        pending_masks: tuple[tuple[str, tuple[bool, ...]], ...],
        pending_mask_start_index: int,
    ) -> None:
        super().__init__(message)
        self.pending_samples = pending_samples
        self.pending_start_index = pending_start_index
        self.pending_masks = pending_masks
        self.pending_mask_start_index = pending_mask_start_index


class OnlineEncodingError(RuntimeError):
    """Online work ceiling reached; candidate and unfinished segment are retained."""

    def __init__(
        self,
        message: str,
        *,
        pending_samples: tuple[float, ...],
        pending_start_index: int,
        pending_masks: tuple[tuple[str, tuple[bool, ...]], ...],
        pending_mask_start_index: int,
    ) -> None:
        super().__init__(message)
        self.pending_samples = pending_samples
        self.pending_start_index = pending_start_index
        self.pending_masks = pending_masks
        self.pending_mask_start_index = pending_mask_start_index


def _candidate_fits(
    pending: list[float],
    candidate: float,
    tolerance: float,
    *,
    comparison_budget_remaining: int,
) -> tuple[bool, int]:
    """Check a proposed endpoint with the exact interpolation used by decoding."""
    if len(pending) <= 1:
        return True, 0

    anchor = pending[0]
    span = len(pending)
    comparisons = 0
    for index, actual in enumerate(pending[1:], start=1):
        comparisons += 1
        if comparisons > comparison_budget_remaining:
            raise OverflowError("online encoding comparison budget exhausted")
        fraction = index / span
        estimate = anchor * (1.0 - fraction) + candidate * fraction
        if _error_for_tolerance_check(actual, estimate, tolerance) > tolerance:
            return False, comparisons
    return True, comparisons


def iter_encode_online(
    values: Iterable[float],
    predicates: Iterable[Predicate] = (),
    tolerance: float = 0.0,
    *,
    max_samples: int = 64,
) -> Iterator[OnlineSegment]:
    """Greedily encode a numeric sequence using bounded pending-segment state.

    A segment is emitted when the next sample proves that extending the current
    line would exceed the sampled-point error bound, when max_samples is
    reached, or at end-of-input. Only the current segment's normalized values
    and predicate bits are retained. Adjacent numeric segments share one
    endpoint; mask bits are emitted once, with mask_start_index identifying
    their first global sample index.

    This is an experimental greedy algorithm, not the finite-batch optimal
    subdivision encoder and not a stable wire format. It uses sample indices,
    does not model timestamps or missing data, and does not promise minimum
    anchor count. Candidate validation scans the pending segment, so total work
    is O(N * max_samples) in the worst case. A hard comparison ceiling bounds
    CPU work; reduce max_samples for long or noisy streams. The iterator's
    memory is bounded by the configured segment size and predicate-mask budget,
    not by total process RSS or memory retained by the caller.

    Invalid samples raise OnlineInputError. Source failures with un-emitted
    samples raise OnlineSourceError. The work ceiling raises OnlineEncodingError;
    each exception exposes pending samples, global start index, and any
    un-emitted predicate masks for an explicit recovery decision.
    """
    if (
        isinstance(max_samples, bool)
        or not isinstance(max_samples, int)
        or not 2 <= max_samples <= _MAX_SAMPLES
    ):
        raise ValueError(
            f"max_samples must be an integer between 2 and {_MAX_SAMPLES}"
        )

    predicate_list: list[Predicate] = []
    for predicate in predicates:
        if len(predicate_list) >= _MAX_PREDICATES:
            raise ValueError(
                f"predicate count exceeds maximum {_MAX_PREDICATES}"
            )
        predicate_list.append(predicate)
    predicate_tuple = tuple(predicate_list)

    # Validate tolerance, predicate types/names, and per-segment mask budget
    # before consuming any source values.
    configuration = encode((), predicate_tuple, tolerance)
    tolerance_value = configuration.max_error_bound
    _check_mask_budget(max_samples, len(predicate_tuple))

    source = iter(values)
    pending: list[float] = []
    pending_masks: list[list[bool]] = [[] for _ in predicate_tuple]
    start_index = 0
    owns_start_mask = True
    comparisons_used = 0

    while True:
        try:
            raw_value = next(source)
        except StopIteration:
            break
        except Exception as exc:
            if pending and (owns_start_mask or len(pending) > 1):
                mask_start_index = start_index + (0 if owns_start_mask else 1)
                raise OnlineSourceError(
                    "sample source failed; inspect pending_samples before retrying",
                    pending_samples=tuple(pending),
                    pending_start_index=start_index,
                    pending_masks=_online_pending_masks(
                        predicate_tuple, pending_masks
                    ),
                    pending_mask_start_index=mask_start_index,
                ) from exc
            raise

        try:
            sample = _normalize_sample(raw_value)
        except ValueError as exc:
            mask_start_index = start_index + (0 if owns_start_mask else 1)
            raise OnlineInputError(
                str(exc),
                pending_samples=tuple(pending),
                pending_start_index=start_index,
                pending_masks=_online_pending_masks(
                    predicate_tuple, pending_masks
                ),
                pending_mask_start_index=mask_start_index,
                rejected_value=raw_value,
            ) from exc

        current_mask = tuple(
            predicate.evaluate(sample) for predicate in predicate_tuple
        )

        if not pending:
            pending.append(sample)
            for mask, bit in zip(pending_masks, current_mask):
                mask.append(bit)
            continue

        budget_remaining = _MAX_ONLINE_COMPARISONS - comparisons_used
        try:
            fits, comparisons = _candidate_fits(
                pending,
                sample,
                tolerance_value,
                comparison_budget_remaining=budget_remaining,
            )
        except OverflowError as exc:
            failed_masks = [
                list(mask) + [bit]
                for mask, bit in zip(pending_masks, current_mask)
            ]
            mask_start_index = start_index + (0 if owns_start_mask else 1)
            raise OnlineEncodingError(
                "online encoding comparison budget exhausted; inspect pending_samples",
                pending_samples=tuple(pending) + (sample,),
                pending_start_index=start_index,
                pending_masks=_online_pending_masks(
                    predicate_tuple, failed_masks
                ),
                pending_mask_start_index=mask_start_index,
            ) from exc
        comparisons_used += comparisons

        if fits:
            pending.append(sample)
            for mask, bit in zip(pending_masks, current_mask):
                mask.append(bit)

            if len(pending) >= max_samples:
                segment = _make_online_segment(
                    start_index,
                    pending,
                    pending_masks,
                    predicate_tuple,
                    tolerance_value,
                    owns_start_mask,
                )
                yield segment
                start_index += len(pending) - 1
                pending = [sample]
                pending_masks = [[] for _ in predicate_tuple]
                owns_start_mask = False
        else:
            # The last accepted sample is the right endpoint of the completed
            # segment and the left endpoint of the next one. Its mask bit was
            # already emitted in the completed segment and is not repeated.
            if len(pending) < 2:
                raise AssertionError(
                    "a one-point segment cannot reject its first extension"
                )
            segment = _make_online_segment(
                start_index,
                pending,
                pending_masks,
                predicate_tuple,
                tolerance_value,
                owns_start_mask,
            )
            yield segment
            boundary = pending[-1]
            start_index += len(pending) - 1
            pending = [boundary, sample]
            pending_masks = [[bit] for bit in current_mask]
            owns_start_mask = False

    # A carried boundary was already emitted as the previous segment's right
    # endpoint. Do not emit it twice when the source ends after a size flush.
    if pending and (owns_start_mask or len(pending) > 1):
        yield _make_online_segment(
            start_index,
            pending,
            pending_masks,
            predicate_tuple,
            tolerance_value,
            owns_start_mask,
        )
