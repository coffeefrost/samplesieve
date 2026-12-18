"""Independent quadratic-worst-case greedy-chord reference baseline.

This is deliberately NOT called Swinging Door: it tests each candidate chord
against every sample in the proposed segment and therefore provides a simple,
auditable sampled-point max-absolute-error reference. It is intended for small
benchmark fixtures, not streaming or production use.
"""
from __future__ import annotations

import math
from collections.abc import Iterable

_MAX_SAMPLES = 512
# A single maximally extended segment inspects 1 + 2 + ... + 510 interior
# samples; splitting the trace cannot increase this triangular upper bound.
_MAX_COMPARISONS = (_MAX_SAMPLES - 1) * (_MAX_SAMPLES - 2) // 2


def _finite_float(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number")
    try:
        number = float(value)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a finite number") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number")
    return number


def _validated_samples(values: Iterable[float]) -> list[float]:
    samples: list[float] = []
    try:
        iterator = iter(values)
    except TypeError as exc:
        raise ValueError("values must be an iterable of finite numbers") from exc
    for value in iterator:
        if len(samples) >= _MAX_SAMPLES:
            raise ValueError(f"sample count exceeds maximum {_MAX_SAMPLES}")
        samples.append(_finite_float(value, "values"))
    return samples


def _validated_tolerance(tolerance: float) -> float:
    number = _finite_float(tolerance, "tolerance")
    if number < 0:
        raise ValueError("tolerance must be a finite non-negative number")
    return number


def encode_greedy_chord(
    values: Iterable[float],
    tolerance: float,
    *,
    max_comparisons: int = _MAX_COMPARISONS,
) -> tuple[tuple[int, float], ...]:
    """Return original-sample anchors whose linear chords meet the error bound.

    The algorithm greedily extends the current chord until the first candidate
    endpoint that violates the bound, then emits the preceding sample. It is
    intentionally conservative: a later endpoint that might make a chord
    feasible again is not searched after the first violation.
    """
    tolerance = _validated_tolerance(tolerance)
    if (
        isinstance(max_comparisons, bool)
        or not isinstance(max_comparisons, int)
        or max_comparisons < 0
        or max_comparisons > _MAX_COMPARISONS
    ):
        raise ValueError(
            f"max_comparisons must be an integer between 0 and {_MAX_COMPARISONS}"
        )

    samples = _validated_samples(values)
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
    """Reconstruct a piecewise-linear trace after validating all input bounds."""
    if isinstance(length, bool) or not isinstance(length, int):
        raise ValueError("length must be an integer")
    if length < 0 or length > _MAX_SAMPLES:
        raise ValueError(f"length must be between 0 and {_MAX_SAMPLES}")
    if not isinstance(anchors, (tuple, list)):
        raise ValueError("anchors must be a tuple or list")
    if length == 0:
        if anchors:
            raise ValueError("empty trace cannot have anchors")
        return []
    if not anchors or len(anchors) > length:
        raise ValueError("anchors must include both endpoints")

    normalized: list[tuple[int, float]] = []
    for anchor in anchors:
        if not isinstance(anchor, (tuple, list)) or len(anchor) != 2:
            raise ValueError("each anchor must contain an index and value")
        index, raw_value = anchor
        if isinstance(index, bool) or not isinstance(index, int):
            raise ValueError("anchor indices must be integers")
        if index < 0 or index >= length:
            raise ValueError("anchor indices must be in range")
        value = _finite_float(raw_value, "anchor values")
        normalized.append((index, value))

    if normalized[0][0] != 0 or normalized[-1][0] != length - 1:
        raise ValueError("anchors must include both endpoints")
    if length == 1:
        if len(normalized) != 1:
            raise ValueError("single-sample trace must have one anchor")
        return [normalized[0][1]]
    if len(normalized) < 2:
        raise ValueError("multi-sample trace must have at least two anchors")
    if any(right[0] <= left[0] for left, right in zip(normalized, normalized[1:])):
        raise ValueError("anchor indices must be strictly increasing")

    out = [0.0] * length
    for (i0, v0), (i1, v1) in zip(normalized, normalized[1:]):
        span = i1 - i0
        for index in range(i0, i1 + 1):
            fraction = (index - i0) / span
            out[index] = v0 * (1.0 - fraction) + v1 * fraction
    return out


def verify_greedy_chord(
    values: Iterable[float],
    anchors: tuple[tuple[int, float], ...],
    tolerance: float,
) -> float:
    """Return measured max absolute error, raising if the bound is violated."""
    tolerance = _validated_tolerance(tolerance)
    samples = _validated_samples(values)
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
