"""Small, bounded reference for previous-Snapshot swinging-door archiving.

This models a documented PI/FactoryTalk-style archive state machine:
when a new Snapshot arrives, the previous Snapshot is considered for archival.
It is not a synthetic-endpoint encoder and is not a clone of vendor internals.

Scope is geometry only: fixed engineering-unit deviation, strictly increasing
timestamps, linear reconstruction, and no CompMin/CompMax/Step/bypass policy.
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from fractions import Fraction

MAX_POINTS = 100_000


def _finite_float(value: object, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a finite number")
    try:
        result = float(value)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a finite number") from exc
    if not math.isfinite(result):
        raise ValueError(f"{label} must be a finite number")
    return result


def _timestamp(value: object) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("timestamps must be finite numeric values")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("timestamps must be finite numeric values")
    return value


def _delta(later: int | float, earlier: int | float) -> float:
    # Subtract integer epoch timestamps before converting to float. Converting
    # each absolute timestamp first could erase small deltas near large epochs.
    try:
        if isinstance(later, int) and isinstance(earlier, int):
            # Preserve exact integer epoch deltas before any float conversion.
            raw_delta = later - earlier
        else:
            # Fraction treats a float as its exact binary64 rational value,
            # avoiding int/float coercion that can erase a one-tick difference
            # when the integer timestamp is larger than 2**53.
            raw_delta = Fraction(later) - Fraction(earlier)
        delta = float(raw_delta)
    except (OverflowError, TypeError, ValueError, ZeroDivisionError) as exc:
        raise ValueError("timestamp difference is outside the supported range") from exc
    if not math.isfinite(delta) or delta <= 0.0:
        raise ValueError("timestamps must be strictly increasing with finite deltas")
    return delta


def _read_points(points: Iterable[tuple[int | float, float]]) -> list[tuple[int | float, float]]:
    try:
        iterator = iter(points)
    except TypeError as exc:
        raise ValueError("points must be an iterable of (timestamp, value) pairs") from exc

    result: list[tuple[int | float, float]] = []
    previous_time: int | float | None = None
    for point in iterator:
        if len(result) >= MAX_POINTS:
            raise ValueError(f"point count exceeds maximum {MAX_POINTS}")
        if not isinstance(point, (tuple, list)) or len(point) != 2:
            raise ValueError("each point must contain exactly a timestamp and value")
        time = _timestamp(point[0])
        value = _finite_float(point[1], "values")
        if previous_time is not None:
            _delta(time, previous_time)
        result.append((time, value))
        previous_time = time
    return result


def _slope(
    anchor: tuple[int | float, float],
    point: tuple[int | float, float],
) -> float:
    dt = _delta(point[0], anchor[0])
    dy = point[1] - anchor[1]
    if not math.isfinite(dy):
        raise ValueError("value difference is outside the supported range")
    slope = dy / dt
    if not math.isfinite(slope):
        raise ValueError("slope is outside the supported numeric range")
    return slope


def _slope_bounds(
    anchor: tuple[int | float, float],
    point: tuple[int | float, float],
    comp_dev: float,
) -> tuple[float, float]:
    """Return lower and upper feasible slopes from anchor to point."""
    dt = _delta(point[0], anchor[0])
    dy = point[1] - anchor[1]
    lower_numerator = dy - comp_dev
    upper_numerator = dy + comp_dev
    if not math.isfinite(lower_numerator) or not math.isfinite(upper_numerator):
        raise ValueError("deviation envelope exceeds the supported numeric range")
    lower = lower_numerator / dt
    upper = upper_numerator / dt
    if not math.isfinite(lower) or not math.isfinite(upper):
        raise ValueError("slope envelope is outside the supported numeric range")
    return lower, upper


def compress_previous_snapshot(
    points: Iterable[tuple[int | float, float]],
    comp_dev: float,
) -> tuple[tuple[int | float, float], ...]:
    """Return archived original points using a previous-Snapshot door rule.

    comp_dev is the absolute deviation half-width in the same engineering
    units as the values. Input timestamps must be strictly increasing.

    The algorithm retains a feasible slope interval from the latest archived
    point. When the line from that archived point to a newly arrived Snapshot
    leaves the interval, it archives the previous Snapshot, reopens the door
    from that archived point to the current Snapshot, and continues.

    End-of-stream flush checks the penultimate Snapshot against a door
    initialized from the final Snapshot, then emits the final Snapshot. This
    mirrors the independently inspected reference state machine and can
    conservatively retain a penultimate point even when the maximum error
    would still equal (rather than exceed) comp_dev.
    """
    deviation = _finite_float(comp_dev, "comp_dev")
    if deviation < 0.0:
        raise ValueError("comp_dev must be non-negative")

    samples = _read_points(points)
    count = len(samples)
    if count == 0:
        return ()
    if count == 1:
        return (samples[0],)

    archived = [samples[0]]
    anchor_index = 0
    lower_slope = -math.inf
    upper_slope = math.inf

    for incoming_index in range(1, count):
        incoming = samples[incoming_index]
        anchor = samples[anchor_index]
        candidate_slope = _slope(anchor, incoming)

        # Strict comparisons: a slope exactly on the envelope remains valid.
        if candidate_slope < lower_slope or candidate_slope > upper_slope:
            previous_index = incoming_index - 1
            if previous_index <= anchor_index:
                raise AssertionError("previous-Snapshot state is inconsistent")
            archived.append(samples[previous_index])
            anchor_index = previous_index
            lower_slope, upper_slope = _slope_bounds(
                samples[anchor_index], incoming, deviation
            )
        else:
            candidate_lower, candidate_upper = _slope_bounds(
                anchor, incoming, deviation
            )
            lower_slope = max(lower_slope, candidate_lower)
            upper_slope = min(upper_slope, candidate_upper)

    # Final flush: test the penultimate Snapshot against a fresh door from the
    # last archived point to the final Snapshot, then archive the final point.
    final_index = count - 1
    if final_index != anchor_index:
        previous_index = final_index - 1
        if previous_index != anchor_index:
            final_bounds = _slope_bounds(
                samples[anchor_index], samples[final_index], deviation
            )
            previous_slope = _slope(
                samples[anchor_index], samples[previous_index]
            )
            if previous_slope < final_bounds[0] or previous_slope > final_bounds[1]:
                archived.append(samples[previous_index])
        archived.append(samples[final_index])

    return tuple(archived)


def max_abs_error(
    points: Sequence[tuple[int | float, float]] | Iterable[tuple[int | float, float]],
    archived: Sequence[tuple[int | float, float]],
) -> float:
    """Measure maximum absolute error at every original input timestamp.

    The archive must consist of original input points and include both
    endpoints for multi-point input. Reconstruction is piecewise-linear.
    """
    samples = _read_points(points)
    anchors = _read_points(archived)
    if not samples:
        if anchors:
            raise ValueError("empty input cannot have archived points")
        return 0.0
    if not anchors:
        raise ValueError("non-empty input requires archived points")
    if anchors[0] != samples[0] or anchors[-1] != samples[-1]:
        raise ValueError("archive must contain the first and last input points")

    sample_index = 0
    for anchor in anchors:
        while sample_index < len(samples) and samples[sample_index][0] < anchor[0]:
            sample_index += 1
        if sample_index >= len(samples) or samples[sample_index] != anchor:
            raise ValueError("every archived point must be an original input point")

    if len(samples) == 1:
        if len(anchors) != 1:
            raise ValueError("single-point input must have exactly one archived point")
        return 0.0
    if len(anchors) < 2:
        raise ValueError("multi-point input requires at least two archived points")

    # Use exact rationals for the verifier: timestamps and values are first
    # interpreted as their exact input integers / binary64 values. This avoids
    # false nonzero error for exactly collinear values at zero tolerance and
    # prevents the checker from understating an error through float rounding.
    max_error = Fraction(0, 1)
    anchor_index = 0
    for time, actual in samples:
        while anchor_index + 1 < len(anchors) and time > anchors[anchor_index + 1][0]:
            anchor_index += 1
        if anchor_index + 1 >= len(anchors):
            estimate = Fraction.from_float(anchors[-1][1])
        else:
            left = anchors[anchor_index]
            right = anchors[anchor_index + 1]
            if time == left[0]:
                estimate = Fraction.from_float(left[1])
            elif time == right[0]:
                estimate = Fraction.from_float(right[1])
            else:
                time_fraction = (
                    (Fraction(time) - Fraction(left[0]))
                    / (Fraction(right[0]) - Fraction(left[0]))
                )
                estimate = (
                    Fraction.from_float(left[1]) * (1 - time_fraction)
                    + Fraction.from_float(right[1]) * time_fraction
                )
        error = abs(Fraction.from_float(actual) - estimate)
        if error > max_error:
            max_error = error

    if max_error == 0:
        return 0.0
    try:
        rounded = float(max_error)
    except OverflowError:
        return math.inf
    if not math.isfinite(rounded):
        return math.inf
    # Round the reported float upward so a value just above the limit cannot
    # be rounded down and appear to satisfy a strict error bound.
    if Fraction.from_float(rounded) < max_error:
        rounded = math.nextafter(rounded, math.inf)
    return rounded
