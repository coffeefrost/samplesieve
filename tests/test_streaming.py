import pytest

from semtrace import (
    ChunkEncodingError,
    ChunkInputError,
    ChunkSourceError,
    OnlineInputError,
    OnlineSourceError,
    decode_online_segment,
    Predicate,
    decode_numeric,
    from_bytes,
    iter_encode_chunks,
    iter_encode_online,
    query_mask,
    to_bytes,
    verify,
    verify_online_segment,
)


def test_chunks_preserve_numeric_bound_and_exact_predicate_masks():
    values = [0.0, 5.0, 20.0, 0.0, -3.0, 8.0, 0.0]
    predicates = [
        Predicate("spike", "ge", 20.0),
        Predicate("negative", "lt", 0.0),
    ]

    chunks = list(
        iter_encode_chunks(values, predicates, tolerance=0.5, max_samples=3)
    )

    assert [chunk.length for chunk in chunks] == [3, 3, 1]
    offset = 0
    for chunk in chunks:
        original = values[offset : offset + chunk.length]
        report = verify(chunk, original)
        assert report["passed"]
        assert report["numeric_bound_ok"]
        assert report["predicate_masks_exact"]
        assert query_mask(chunk, "spike") == tuple(x >= 20.0 for x in original)
        assert query_mask(chunk, "negative") == tuple(x < 0.0 for x in original)

        restored = from_bytes(to_bytes(chunk))
        assert verify(restored, original)["passed"]
        assert decode_numeric(restored) == decode_numeric(chunk)
        offset += chunk.length
    assert offset == len(values)


def test_chunk_iterator_is_pull_based_and_does_not_read_ahead():
    consumed = []

    def source():
        for value in range(5):
            consumed.append(value)
            yield float(value)

    chunks = iter_encode_chunks(source(), max_samples=2)

    first = next(chunks)
    assert first.length == 2
    assert consumed == [0, 1]

    second = next(chunks)
    assert second.length == 2
    assert consumed == [0, 1, 2, 3]

    third = next(chunks)
    assert third.length == 1
    assert consumed == [0, 1, 2, 3, 4]

    with pytest.raises(StopIteration):
        next(chunks)
    assert consumed == [0, 1, 2, 3, 4]


def test_predicate_generator_is_consumed_once_and_reused_for_each_chunk():
    predicates = (
        predicate
        for predicate in [Predicate("positive", "gt", 0.0)]
    )
    chunks = list(
        iter_encode_chunks([-1.0, 1.0, -2.0, 2.0], predicates, max_samples=2)
    )

    assert len(chunks) == 2
    assert query_mask(chunks[0], "positive") == (False, True)
    assert query_mask(chunks[1], "positive") == (False, True)


def test_empty_input_yields_no_empty_chunk():
    assert list(iter_encode_chunks([], max_samples=2)) == []


@pytest.mark.parametrize("max_samples", [0, -1, True, False, 1.5, "2", 1_000_001])
def test_invalid_chunk_size_is_rejected_before_consuming_source(max_samples):
    consumed = []

    def source():
        consumed.append(True)
        yield 1.0

    chunks = iter_encode_chunks(source(), max_samples=max_samples)
    with pytest.raises(ValueError, match="max_samples"):
        next(chunks)
    assert consumed == []


def test_empty_input_still_validates_tolerance_and_predicates():
    with pytest.raises(ValueError, match="tolerance"):
        list(iter_encode_chunks([], tolerance=-1.0))

    with pytest.raises(ValueError, match="unique"):
        list(
            iter_encode_chunks(
                [],
                [Predicate("duplicate", "gt", 0), Predicate("duplicate", "lt", 5)],
            )
        )


def test_failed_chunk_is_not_emitted_as_a_valid_partial_result():
    chunks = iter_encode_chunks([1.0, 2.0, "not-a-number"], max_samples=2)

    first = next(chunks)
    assert first.length == 2
    with pytest.raises(ValueError, match="finite numbers"):
        next(chunks)


def test_chunk_and_predicate_mask_resource_budget_is_checked_up_front():
    too_many_masks = [Predicate(f"p{i}", "gt", 0.0) for i in range(5)]
    with pytest.raises(ValueError, match="total predicate mask cells"):
        next(
            iter_encode_chunks(
                iter(()),
                too_many_masks,
                max_samples=1_000_000,
            )
        )


def test_iterator_rejects_invalid_sample_before_consuming_later_source_values():
    consumed = []

    def source():
        consumed.append("first")
        yield 1.0
        consumed.append("invalid")
        yield "not-a-number"
        consumed.append("must-not-be-read")
        yield 3.0

    chunks = iter_encode_chunks(source(), max_samples=3)
    with pytest.raises(ChunkInputError, match="finite numbers") as error:
        next(chunks)

    assert consumed == ["first", "invalid"]
    assert error.value.pending_samples == (1.0,)
    assert error.value.rejected_value == "not-a-number"


@pytest.mark.parametrize(
    "invalid",
    [True, "1.0", b"1.0", bytearray(b"1.0"), float("nan"), float("inf"), 10**400],
)
def test_iterator_validates_each_sample_with_batch_encoder_rules(invalid):
    chunks = iter_encode_chunks([1.0, invalid, 2.0], max_samples=3)
    is_textual_or_integer = isinstance(invalid, (bool, str, bytes, bytearray, int))
    expected = "finite numbers" if is_textual_or_integer else "finite"
    with pytest.raises(ValueError, match=expected):
        next(chunks)


def test_source_failure_exposes_uncommitted_samples():
    def source():
        yield 1.0
        yield 2.0
        raise OSError("source disconnected")

    chunks = iter_encode_chunks(source(), max_samples=3)
    with pytest.raises(ChunkSourceError, match="pending_samples") as error:
        next(chunks)

    assert error.value.pending_samples == (1.0, 2.0)
    assert isinstance(error.value.__cause__, OSError)


def test_encoding_failure_exposes_complete_uncommitted_chunk(monkeypatch):
    import semtrace.streaming as streaming

    real_encode = streaming.encode

    def fail_nonempty(values, predicates=(), tolerance=0.0):
        values = list(values)
        if values:
            raise RuntimeError("synthetic encode failure")
        return real_encode(values, predicates, tolerance)

    monkeypatch.setattr(streaming, "encode", fail_nonempty)
    chunks = iter_encode_chunks([1.0, 2.0], max_samples=2)

    with pytest.raises(ChunkEncodingError, match="pending_samples") as error:
        next(chunks)

    assert error.value.pending_samples == (1.0, 2.0)
    assert isinstance(error.value.__cause__, RuntimeError)


def _assert_online_mask_coverage(values, segments, predicates):
    emitted = {predicate.name: {} for predicate in predicates}
    for segment in segments:
        original = values[segment.start_index : segment.end_index + 1]
        assert verify_online_segment(segment, original)["passed"]
        decoded = decode_online_segment(segment)
        assert len(decoded) == segment.sample_count
        for name, mask in segment.masks:
            for offset, bit in enumerate(mask):
                index = segment.mask_start_index + offset
                assert index not in emitted[name]
                emitted[name][index] = bit
    for predicate in predicates:
        assert sorted(emitted[predicate.name]) == list(range(len(values)))
        assert tuple(emitted[predicate.name][i] for i in range(len(values))) == tuple(
            predicate.evaluate(value) for value in values
        )


def test_online_encoder_preserves_error_bound_and_emits_exact_masks_once():
    values = [0.0, 1.0, 2.0, 100.0, 101.0, 102.0, 50.0, 0.0]
    predicates = (
        Predicate("high", "ge", 50.0),
        Predicate("positive", "gt", 0.0),
    )
    segments = list(
        iter_encode_online(values, predicates, tolerance=0.25, max_samples=5)
    )

    assert segments
    assert segments[0].start_index == 0
    assert all(
        left.end_index == right.start_index
        for left, right in zip(segments, segments[1:])
    )
    _assert_online_mask_coverage(values, segments, predicates)


def test_online_encoder_uses_bounded_segments_and_nonduplicated_mask_ranges():
    values = [0.0, 1.0, 2.0, 3.0, 4.0]
    predicate = Predicate("odd", "eq", 1.0)
    segments = list(
        iter_encode_online(values, [predicate], tolerance=0.0, max_samples=3)
    )

    assert [(item.start_index, item.end_index) for item in segments] == [
        (0, 2),
        (2, 4),
    ]
    assert [item.mask_start_index for item in segments] == [0, 3]
    assert [len(item.masks[0][1]) for item in segments] == [3, 2]
    _assert_online_mask_coverage(values, segments, (predicate,))


def test_online_encoder_closes_segment_when_next_sample_breaks_error_bound():
    values = [0.0, 1.0, 2.0, 100.0, 101.0]
    segments = list(iter_encode_online(values, tolerance=0.1, max_samples=8))

    assert [(item.start_index, item.end_index) for item in segments] == [
        (0, 2),
        (2, 3),
        (3, 4),
    ]
    assert all(
        left.end_index == right.start_index
        for left, right in zip(segments, segments[1:])
    )
    for segment in segments:
        source = values[segment.start_index : segment.end_index + 1]
        assert verify_online_segment(segment, source)["passed"]


def test_online_encoder_is_pull_based_and_uses_one_sample_lookahead():
    consumed = []

    def source():
        for value in [0.0, 1.0, 2.0, 100.0, 101.0]:
            consumed.append(value)
            yield value

    segments = iter_encode_online(source(), tolerance=0.1, max_samples=8)
    first = next(segments)

    assert first.start_index == 0
    assert first.end_index == 2
    assert consumed == [0.0, 1.0, 2.0, 100.0]

    second = next(segments)
    assert second.start_index == 2
    assert second.end_index == 3
    assert consumed == [0.0, 1.0, 2.0, 100.0, 101.0]

    third = next(segments)
    assert third.start_index == 3
    assert third.end_index == 4
    with pytest.raises(StopIteration):
        next(segments)


def test_online_encoder_handles_empty_and_single_sample_sources():
    predicate = Predicate("positive", "gt", 0.0)
    assert list(iter_encode_online([], [predicate])) == []

    segments = list(iter_encode_online([2.0], [predicate]))
    assert len(segments) == 1
    assert segments[0].sample_count == 1
    assert segments[0].anchors == ((0, 2.0),)
    assert segments[0].mask_start_index == 0
    assert segments[0].masks == (("positive", (True,)),)
    assert verify_online_segment(segments[0], [2.0])["passed"]


def test_online_input_error_retains_pending_samples_and_masks():
    predicate = Predicate("high", "ge", 2.0)
    segments = iter_encode_online([1.0, 2.0, "bad", 3.0], [predicate], max_samples=8)

    with pytest.raises(OnlineInputError) as error:
        next(segments)

    assert error.value.pending_samples == (1.0, 2.0)
    assert error.value.pending_start_index == 0
    assert error.value.pending_mask_start_index == 0
    assert error.value.pending_masks == (("high", (False, True)),)
    assert error.value.rejected_value == "bad"


def test_online_source_error_retains_unemitted_segment():
    def source():
        yield 1.0
        yield 2.0
        raise OSError("source disconnected")

    segments = iter_encode_online(source(), max_samples=8)
    with pytest.raises(OnlineSourceError) as error:
        next(segments)

    assert error.value.pending_samples == (1.0, 2.0)
    assert error.value.pending_start_index == 0
    assert isinstance(error.value.__cause__, OSError)


@pytest.mark.parametrize("max_samples", [0, 1, -1, True, False, 1.5, "2", 4_097, 1_000_001])
def test_online_invalid_segment_size_is_rejected_before_source_consumption(max_samples):
    consumed = []

    def source():
        consumed.append(True)
        yield 1.0

    segments = iter_encode_online(source(), max_samples=max_samples)
    with pytest.raises(ValueError, match="max_samples"):
        next(segments)
    assert consumed == []


def test_online_encoder_randomized_small_sequences_preserve_guarantees():
    import random

    for seed in range(40):
        randomizer = random.Random(seed)
        values = [randomizer.uniform(-1000.0, 1000.0) for _ in range(35)]
        tolerance = randomizer.choice((0.0, 0.01, 1.0, 25.0, 1000.0))
        predicates = (
            Predicate("above_zero", "ge", 0.0),
            Predicate("below_limit", "lt", 500.0),
        )
        segments = list(
            iter_encode_online(
                values,
                predicates,
                tolerance=tolerance,
                max_samples=randomizer.randint(2, 12),
            )
        )
        _assert_online_mask_coverage(values, segments, predicates)



def test_online_encoder_handles_extreme_float_shapes_and_exact_tolerance_tie():
    import math
    import sys

    smallest_subnormal = math.ulp(0.0)
    maximum = sys.float_info.max
    above_one = math.nextafter(1.0, math.inf)

    cases = [
        ([0.0, 1.0, 0.0], 1.0),
        ([0.0, above_one, 0.0], 1.0),
        ([0.0, smallest_subnormal, 2 * smallest_subnormal], smallest_subnormal),
        ([-maximum, 0.0, maximum], 0.0),
        ([maximum, maximum, maximum, maximum], 0.0),
        ([-0.0, 0.0, -0.0], 0.0),
        ([maximum, 0.0, -maximum], 0.0),
    ]
    predicate = Predicate("nonnegative", "ge", 0.0)

    for values, tolerance in cases:
        segments = list(
            iter_encode_online(
                values, [predicate], tolerance=tolerance, max_samples=8
            )
        )
        assert segments
        _assert_online_mask_coverage(values, segments, (predicate,))
        assert all(segment.sample_count <= 8 for segment in segments)

    exact_tie = list(iter_encode_online([0.0, 1.0, 0.0], tolerance=1.0))
    above_tie = list(iter_encode_online([0.0, above_one, 0.0], tolerance=1.0))
    assert len(exact_tie) == 1
    assert len(above_tie) == 2


def test_online_source_error_after_emission_preserves_next_segment_mask_ownership():
    predicate = Predicate("at_least_two", "ge", 2.0)

    def source():
        yield 0.0
        yield 1.0
        yield 2.0
        yield 100.0
        raise OSError("source disconnected after first segment")

    segments = iter_encode_online(
        source(), [predicate], tolerance=0.1, max_samples=8
    )
    first = next(segments)
    assert (first.start_index, first.end_index) == (0, 2)
    assert first.masks == (("at_least_two", (False, False, True)),)

    with pytest.raises(OnlineSourceError) as error:
        next(segments)

    assert error.value.pending_samples == (2.0, 100.0)
    assert error.value.pending_start_index == 2
    assert error.value.pending_mask_start_index == 3
    assert error.value.pending_masks == (("at_least_two", (True,)),)



def test_online_segment_validation_rejects_malformed_mask_entries():
    from semtrace import OnlineSegment

    predicate = Predicate("p", "gt", 0.0)
    segment = OnlineSegment(
        start_index=0,
        sample_count=2,
        first_value=1.0,
        last_value=2.0,
        tolerance=0.0,
        predicates=(predicate,),
        masks=(("p", (True, True)), ("unexpected",)),
        mask_start_index=0,
    )
    with pytest.raises(ValueError, match="mask entry"):
        decode_online_segment(segment)


def test_online_segment_validation_enforces_mask_cell_budget(monkeypatch):
    import semtrace.core as core
    from semtrace import OnlineSegment

    predicate = Predicate("p", "gt", 0.0)
    segment = OnlineSegment(
        start_index=0,
        sample_count=2,
        first_value=1.0,
        last_value=2.0,
        tolerance=0.0,
        predicates=(predicate,),
        masks=(("p", (True, True)),),
        mask_start_index=0,
    )
    monkeypatch.setattr(core, "_MAX_TOTAL_MASK_BITS", 1)
    with pytest.raises(ValueError, match="total predicate mask cells"):
        verify_online_segment(segment, [1.0, 2.0])



def test_online_segment_decoder_rejects_oversized_manual_segment():
    from semtrace import OnlineSegment

    segment = OnlineSegment(
        start_index=0,
        sample_count=4097,
        first_value=0.0,
        last_value=1.0,
        tolerance=1.0,
        predicates=(),
        masks=(),
        mask_start_index=0,
    )
    with pytest.raises(ValueError, match="sample count"):
        decode_online_segment(segment)



@pytest.mark.parametrize("bad_tolerance", [True, -1.0, float("nan"), float("inf"), "1.0"])
def test_online_segment_validation_rejects_invalid_tolerance(bad_tolerance):
    from semtrace import OnlineSegment

    segment = OnlineSegment(
        start_index=0,
        sample_count=2,
        first_value=1.0,
        last_value=2.0,
        tolerance=bad_tolerance,
        predicates=(),
        masks=(),
        mask_start_index=0,
    )
    with pytest.raises(ValueError, match="tolerance"):
        decode_online_segment(segment)
