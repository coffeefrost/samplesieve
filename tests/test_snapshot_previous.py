import itertools
import random

import pytest

from benchmarks.snapshot_previous import (
    MAX_POINTS,
    compress_previous_snapshot,
    max_abs_error,
)


def test_empty_and_single_point():
    assert compress_previous_snapshot([], 1.0) == ()
    one = ((123, 4.5),)
    assert compress_previous_snapshot(one, 0.0) == one
    assert max_abs_error(one, one) == 0.0


def test_straight_line_collapses_to_endpoints():
    points = tuple((index, 3.0 * index - 7.0) for index in range(100))
    archived = compress_previous_snapshot(points, 0.25)
    assert archived == (points[0], points[-1])
    assert max_abs_error(points, archived) == pytest.approx(0.0)


def test_crossing_archives_previous_snapshot_not_triggering_snapshot():
    points = ((0, 0.0), (1, 0.0), (2, 3.0), (3, 6.0))
    archived = compress_previous_snapshot(points, 1.0)

    # The point at t=2 triggers the close; t=1 is archived and t=2 remains
    # the new door's current Snapshot. It is not dropped or emitted twice.
    assert archived == (points[0], points[1], points[3])
    assert max_abs_error(points, archived) <= 1.0


def test_boundary_equality_is_not_an_online_crossing_but_flush_checks_penultimate():
    points = ((0, 0.0), (1, 1.0), (2, 4.0))
    archived = compress_previous_snapshot(points, 1.0)

    # The online door remains open at exact equality. The independent
    # reference's final flush nevertheless archives the penultimate Snapshot
    # against its freshly initialized final door.
    assert archived == points
    assert max_abs_error(points, archived) == 0.0


def test_point_just_outside_boundary_closes_door():
    points = ((0, 0.0), (1, 1.0), (2, 4.000001))
    archived = compress_previous_snapshot(points, 1.0)

    assert points[1] in archived
    assert points[-1] in archived
    assert max_abs_error(points, archived) <= 1.0


def test_final_flush_checks_penultimate_snapshot():
    points = ((0, -3.0), (1, -3.0), (2, -1.0))
    archived = compress_previous_snapshot(points, 1.0)

    # The reference flush conservatively emits the penultimate point when it
    # falls outside the freshly initialized final door's slope range.
    assert archived == points
    assert max_abs_error(points, archived) == 0.0


def test_irregular_timestamps_and_linear_reconstruction():
    points = ((0, 0.0), (3, 3.0), (11, 11.0), (25, 25.0))
    archived = compress_previous_snapshot(points, 0.01)

    assert archived == (points[0], points[-1])
    assert max_abs_error(points, archived) == pytest.approx(0.0)


def test_large_integer_epoch_timestamps_preserve_small_deltas():
    start = 9_007_199_254_740_992
    points = ((start, 0.0), (start + 1, 1.0), (start + 2, 2.0))
    archived = compress_previous_snapshot(points, 0.0)

    assert archived == (points[0], points[-1])
    assert max_abs_error(points, archived) == pytest.approx(0.0)


def test_randomized_property_error_bound():
    rng = random.Random(173)
    for _ in range(500):
        count = rng.randint(2, 60)
        time = 0
        points = []
        for _ in range(count):
            time += rng.randint(1, 20)
            points.append((time, rng.uniform(-100.0, 100.0)))
        deviation = rng.uniform(0.0, 15.0)
        archived = compress_previous_snapshot(points, deviation)
        assert max_abs_error(points, archived) <= deviation


def test_exhaustive_small_integer_sequences_obey_error_bound():
    for count in range(2, 6):
        for values in itertools.product(range(-2, 3), repeat=count):
            points = tuple((index, float(value)) for index, value in enumerate(values))
            for deviation in (0.0, 0.5, 1.0, 1.5, 2.0):
                archived = compress_previous_snapshot(points, deviation)
                assert max_abs_error(points, archived) <= deviation


@pytest.mark.parametrize(
    "points,deviation",
    [
        (((0, True), (1, 1.0)), 1.0),
        (((0, 0.0), (1, float("nan"))), 1.0),
        (((0, 0.0), (1, float("inf"))), 1.0),
        (((0, 0.0), (1, 1.0)), True),
        (((0, 0.0), (1, 1.0)), -0.1),
        (((0, 0.0), (1, 1.0)), float("inf")),
        (((0, 0.0), (0, 1.0)), 1.0),
        (((1, 0.0), (0, 1.0)), 1.0),
        ((("0", 0.0), (1, 1.0)), 1.0),
        (((0, 0.0), (1, "1")), 1.0),
        (((0, 0.0, 2), (1, 1.0, 2)), 1.0),
    ],
)
def test_rejects_invalid_inputs(points, deviation):
    with pytest.raises(ValueError):
        compress_previous_snapshot(points, deviation)


def test_rejects_oversized_iterable():
    with pytest.raises(ValueError, match="point count exceeds"):
        compress_previous_snapshot(((i, float(i)) for i in range(MAX_POINTS + 1)), 0.0)


def test_error_verifier_rejects_non_original_or_missing_archive_points():
    points = ((0, 0.0), (1, 1.0), (2, 2.0))
    with pytest.raises(ValueError, match="original input point"):
        max_abs_error(points, ((0, 0.0), (1.5, 1.5), (2, 2.0)))
    with pytest.raises(ValueError, match="first and last"):
        max_abs_error(points, ((1, 1.0), (2, 2.0)))


def test_verifier_rejects_invalid_archive_order():
    points = ((0, 0.0), (1, 1.0), (2, 2.0), (3, 3.0))
    with pytest.raises(ValueError):
        max_abs_error(points, ((0, 0.0), (2, 2.0), (1, 1.0), (3, 3.0)))

def test_mixed_integer_and_float_epoch_timestamps_preserve_exact_delta():
    start = 2**53
    points = ((float(start), 0.0), (start + 1, 1.0), (start + 2, 2.0))
    archived = compress_previous_snapshot(points, 0.0)

    assert archived == (points[0], points[-1])
    assert max_abs_error(points, archived) == 0.0
