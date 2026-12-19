"""Sample-wise and event-level mask fidelity helpers for benchmarks."""
from __future__ import annotations

from collections.abc import Iterable


def _coerce_mask(mask: Iterable[bool], label: str) -> tuple[bool, ...]:
    try:
        values = tuple(mask)
    except TypeError as exc:
        raise ValueError(f"{label} mask must be iterable") from exc
    if any(type(value) is not bool for value in values):
        raise ValueError(f"{label} mask must contain only Boolean values")
    return values


def event_runs(mask: Iterable[bool]) -> tuple[tuple[int, int], ...]:
    """Return maximal true runs as half-open sample-index intervals."""
    values = _coerce_mask(mask, "event")
    runs: list[tuple[int, int]] = []
    start: int | None = None
    for index, active in enumerate(values):
        if active and start is None:
            start = index
        elif not active and start is not None:
            runs.append((start, index))
            start = None
    if start is not None:
        runs.append((start, len(values)))
    return tuple(runs)


def sample_metrics(
    reference: Iterable[bool], observed: Iterable[bool]
) -> dict[str, int | float | None]:
    """Compare two aligned Boolean masks at each original sample index."""
    expected = _coerce_mask(reference, "reference")
    actual = _coerce_mask(observed, "observed")
    if len(expected) != len(actual):
        raise ValueError("reference and observed masks must have equal lengths")

    true_positive = sum(left and right for left, right in zip(expected, actual))
    false_positive = sum(not left and right for left, right in zip(expected, actual))
    false_negative = sum(left and not right for left, right in zip(expected, actual))
    true_negative = sum(not left and not right for left, right in zip(expected, actual))
    predicted_positive = true_positive + false_positive
    reference_positive = true_positive + false_negative
    f1_denominator = 2 * true_positive + false_positive + false_negative
    sample_count = len(expected)

    return {
        "sample_count": sample_count,
        "true_positive": true_positive,
        "false_positive": false_positive,
        "false_negative": false_negative,
        "true_negative": true_negative,
        "precision": (
            true_positive / predicted_positive if predicted_positive else None
        ),
        "recall": (
            true_positive / reference_positive if reference_positive else None
        ),
        "f1": 2 * true_positive / f1_denominator if f1_denominator else None,
        "accuracy": (
            (true_positive + true_negative) / sample_count if sample_count else None
        ),
    }


def event_metrics(
    reference: Iterable[bool], observed: Iterable[bool]
) -> dict[str, int | float | None]:
    """Compare contiguous events with one-to-one matching on sample overlap.

    Each event is a maximal contiguous run of true samples. Two events match
    when their half-open sample-index intervals overlap. Because events within
    either mask are disjoint and ordered, the two-pointer sweep yields a
    maximum-cardinality one-to-one overlap matching.
    """
    expected = _coerce_mask(reference, "reference")
    actual = _coerce_mask(observed, "observed")
    if len(expected) != len(actual):
        raise ValueError("reference and observed masks must have equal lengths")

    reference_runs = event_runs(expected)
    observed_runs = event_runs(actual)
    left = right = matched = 0

    while left < len(reference_runs) and right < len(observed_runs):
        reference_start, reference_stop = reference_runs[left]
        observed_start, observed_stop = observed_runs[right]

        if reference_stop <= observed_start:
            left += 1
        elif observed_stop <= reference_start:
            right += 1
        else:
            matched += 1
            left += 1
            right += 1

    reference_count = len(reference_runs)
    observed_count = len(observed_runs)
    return {
        "reference_event_count": reference_count,
        "observed_event_count": observed_count,
        "matched_event_count": matched,
        "precision": matched / observed_count if observed_count else None,
        "recall": matched / reference_count if reference_count else None,
        "f1": (
            2 * matched / (reference_count + observed_count)
            if reference_count + observed_count
            else None
        ),
    }


def compare_masks(
    reference: Iterable[bool], observed: Iterable[bool]
) -> dict[str, dict[str, int | float | None]]:
    """Return sample-wise and contiguous-event fidelity metrics."""
    expected = _coerce_mask(reference, "reference")
    actual = _coerce_mask(observed, "observed")
    if len(expected) != len(actual):
        raise ValueError("reference and observed masks must have equal lengths")
    return {
        "sample": sample_metrics(expected, actual),
        "event": event_metrics(expected, actual),
    }
