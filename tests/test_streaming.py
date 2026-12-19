import pytest

from semtrace import (
    ChunkEncodingError,
    ChunkInputError,
    ChunkSourceError,
    Predicate,
    decode_numeric,
    from_bytes,
    iter_encode_chunks,
    query_mask,
    to_bytes,
    verify,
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
