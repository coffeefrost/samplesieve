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
) -> dict[str, object]:
    """Compare event counts and timing for one-to-one overlap matches.

    Events are maximal true runs represented as half-open sample-index
    intervals. A pair matches only when the intervals share at least one
    sample. The ordered two-pointer sweep produces a maximum-cardinality
    one-to-one matching. Timing errors are absolute sample-index differences;
    they are not elapsed-time errors unless the caller separately establishes
    a uniform cadence.
    """
    expected = _coerce_mask(reference, "reference")
    actual = _coerce_mask(observed, "observed")
    if len(expected) != len(actual):
        raise ValueError("reference and observed masks must have equal lengths")

    reference_runs = event_runs(expected)
    observed_runs = event_runs(actual)
    left = right = 0
    matched_pairs: list[dict[str, int | float]] = []

    while left < len(reference_runs) and right < len(observed_runs):
        reference_start, reference_stop = reference_runs[left]
        observed_start, observed_stop = observed_runs[right]

        if reference_stop <= observed_start:
            left += 1
        elif observed_stop <= reference_start:
            right += 1
        else:
            intersection = min(reference_stop, observed_stop) - max(
                reference_start, observed_start
            )
            union = max(reference_stop, observed_stop) - min(
                reference_start, observed_start
            )
            matched_pairs.append({
                "reference_start": reference_start,
                "reference_stop": reference_stop,
                "observed_start": observed_start,
                "observed_stop": observed_stop,
                "absolute_onset_error_samples": abs(
                    observed_start - reference_start
                ),
                "absolute_offset_error_samples": abs(
                    observed_stop - reference_stop
                ),
                "absolute_duration_error_samples": abs(
                    (observed_stop - observed_start)
                    - (reference_stop - reference_start)
                ),
                "temporal_iou": intersection / union,
            })
            left += 1
            right += 1

    reference_count = len(reference_runs)
    observed_count = len(observed_runs)
    matched = len(matched_pairs)

    def mean_pair_metric(name: str) -> float | None:
        if not matched_pairs:
            return None
        return sum(float(pair[name]) for pair in matched_pairs) / matched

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
        "mean_absolute_onset_error_samples": mean_pair_metric(
            "absolute_onset_error_samples"
        ),
        "mean_absolute_offset_error_samples": mean_pair_metric(
            "absolute_offset_error_samples"
        ),
        "mean_absolute_duration_error_samples": mean_pair_metric(
            "absolute_duration_error_samples"
        ),
        "mean_temporal_iou": mean_pair_metric("temporal_iou"),
        "matched_event_details": matched_pairs,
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
