"""Independent cubic-worst-case greedy-chord reference baseline.

This is deliberately NOT called Swinging Door: it tests each candidate chord
against every sample in the proposed segment and therefore provides a simple,
auditable sampled-point error-bound reference. It is intended for small
benchmark fixtures, not streaming or production use.
"""
from __future__ import annotations

import math
from collections.abc import Iterable

_MAX_SAMPLES = 512
_MAX_COMPARISONS = 50_000_000


def encode_greedy_chord(
    values: Iterable[float], tolerance: float, *,
    max_comparisons: int = _MAX_COMPARISONS,
) -> tuple[tuple[int, float], ...]:
    """Return original-sample anchors whose linear chords meet the error bound.

    The algorithm greedily extends the current chord until the first candidate
    endpoint that violates the bound, then emits the preceding sample. It is
    intentionally conservative: a later endpoint that might make a chord
    feasible again is not searched after the first violation.
    """
    if isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)):
        raise ValueError("tolerance must be a finite non-negative number")
    tolerance = float(tolerance)
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("tolerance must be a finite non-negative number")
    if isinstance(max_comparisons, bool) or not isinstance(max_comparisons, int) or max_comparisons < 0:
        raise ValueError("max_comparisons must be a non-negative integer")

    samples: list[float] = []
    for value in values:
        if len(samples) >= _MAX_SAMPLES:
            raise ValueError(f"sample count exceeds maximum {_MAX_SAMPLES}")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("values must all be finite numbers")
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("values must all be finite numbers")
        samples.append(number)

    n = len(samples)
    if n == 0:
        return ()
    if n == 1:
        return ((0, samples[0]),)

    anchors: list[tuple[int, float]] = [(0, samples[0])]
    left = 0
    comparisons = 0
    while left < n - 1:
        last_valid = left + 1
        right = left + 2
        while right < n:
            a, b = samples[left], samples[right]
            span = right - left
            valid = True
            for index in range(left + 1, right):
                comparisons += 1
                if comparisons > max_comparisons:
                    raise ValueError(
                        f"reference work exceeds maximum {max_comparisons} comparisons"
                    )
                fraction = (index - left) / span
                estimate = a * (1.0 - fraction) + b * fraction
                if abs(samples[index] - estimate) > tolerance:
                    valid = False
                    break
            if not valid:
                break
            last_valid = right
            right += 1
        anchors.append((last_valid, samples[last_valid]))
        left = last_valid
    return tuple(anchors)


def decode_greedy_chord(
    length: int, anchors: tuple[tuple[int, float], ...]
) -> list[float]:
    """Reconstruct the piecewise-linear reference trace."""
    if isinstance(length, bool) or not isinstance(length, int) or length < 0:
        raise ValueError("length must be a non-negative integer")
    if length == 0:
        if anchors:
            raise ValueError("empty trace cannot have anchors")
        return []
    if not anchors or anchors[0][0] != 0 or anchors[-1][0] != length - 1:
        raise ValueError("anchors must include both endpoints")
    if any(
        not isinstance(anchor, (tuple, list)) or len(anchor) != 2
        for anchor in anchors
    ):
        raise ValueError("each anchor must contain an index and value")
    if any(
        isinstance(index, bool) or not isinstance(index, int)
        or index < 0 or index >= length
        or isinstance(value, bool) or not isinstance(value, (int, float))
        or not math.isfinite(value)
        for index, value in anchors
    ):
        raise ValueError("anchors must contain in-range indices and finite values")
    out = [0.0] * length
    if length == 1:
        if len(anchors) != 1 or anchors[0][0] != 0:
            raise ValueError("single-sample trace must have one anchor")
        return [anchors[0][1]]
    for (i0, v0), (i1, v1) in zip(anchors, anchors[1:]):
        if i1 <= i0:
            raise ValueError("anchor indices must be strictly increasing")
        span = i1 - i0
        for index in range(i0, i1 + 1):
            fraction = (index - i0) / span
            out[index] = v0 * (1.0 - fraction) + v1 * fraction
    return out


def verify_greedy_chord(
    values: Iterable[float], anchors: tuple[tuple[int, float], ...], tolerance: float
) -> float:
    """Return measured max absolute error, raising if the bound is violated."""
    if isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)):
        raise ValueError("tolerance must be a finite non-negative number")
    tolerance = float(tolerance)
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("tolerance must be a finite non-negative number")
    samples: list[float] = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("values must all be finite numbers")
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("values must all be finite numbers")
        samples.append(number)
    reconstructed = decode_greedy_chord(len(samples), anchors)
    error = max(
        (abs(actual - approx) for actual, approx in zip(samples, reconstructed)),
        default=0.0,
    )
    if error > tolerance:
        raise AssertionError(
            f"greedy-chord reference violated tolerance: {error} > {tolerance}"
        )
    return error
