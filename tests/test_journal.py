from concurrent.futures import ThreadPoolExecutor
import os
import subprocess
import sys
from pathlib import Path
import struct
import zlib

import pytest

from semtrace import (
    ChunkJournal,
    IncompleteJournalError,
    JournalCorruptionError,
    JournalError,
    JournalLockError,
    JournalWriteError,
    Predicate,
    encode,
    iter_encode_chunks,
    iter_journal_records,
    query_mask,
    to_bytes,
)
from semtrace.journal import _HEADER, _MAGIC


def _stream(values):
    return encode(values, [Predicate("positive", "gt", 0.0)], tolerance=0.1)


def _frame(sequence, payload):
    header = _HEADER.pack(_MAGIC, sequence, len(payload))
    checksum = struct.pack(">I", zlib.crc32(header + payload) & 0xFFFFFFFF)
    return header + payload + checksum


def test_journal_append_read_and_reopen_continues_sequence(tmp_path):
    path = tmp_path / "chunks.ssj"

    with ChunkJournal(path) as journal:
        first = journal.append(_stream([0.0, 1.0, 0.0]))
        second = journal.append(_stream([2.0, 3.0]))
        assert (first.sequence, second.sequence) == (0, 1)
        assert journal.next_sequence == 2

    records = list(iter_journal_records(path))
    assert [record.sequence for record in records] == [0, 1]
    assert [record.offset for record in records] == sorted(
        record.offset for record in records
    )
    assert [record.stream.length for record in records] == [3, 2]

    with ChunkJournal(path) as journal:
        assert journal.next_sequence == 2
        third = journal.append(_stream([4.0]))
        assert third.sequence == 2

    assert [r.sequence for r in iter_journal_records(path)] == [0, 1, 2]


@pytest.mark.parametrize(
    "component,tail",
    [
        ("header", b"SS"),
        ("payload", _HEADER.pack(_MAGIC, 1, 20) + b"short"),
        ("checksum", _HEADER.pack(_MAGIC, 1, 3) + b"abc" + b"\x01\x02"),
    ],
)
def test_incomplete_final_frame_reports_valid_offset(tmp_path, component, tail):
    path = tmp_path / "incomplete.ssj"
    with ChunkJournal(path) as journal:
        journal.append(_stream([1.0, 2.0]))
    valid_size = path.stat().st_size
    with path.open("ab") as file:
        file.write(tail)

    with pytest.raises(IncompleteJournalError) as error:
        list(iter_journal_records(path))

    assert error.value.valid_end_offset == valid_size
    assert error.value.frame_sequence == 1
    assert error.value.component == component


def test_writer_rejects_incomplete_tail_unless_explicit_repair_is_enabled(tmp_path):
    path = tmp_path / "repair.ssj"
    with ChunkJournal(path) as journal:
        journal.append(_stream([1.0]))
    valid_size = path.stat().st_size

    with path.open("ab") as file:
        file.write(_HEADER.pack(_MAGIC, 1, 100) + b"partial")

    with pytest.raises(IncompleteJournalError):
        ChunkJournal(path)

    with ChunkJournal(path, repair_trailing_partial=True) as journal:
        assert path.stat().st_size == valid_size
        assert journal.next_sequence == 1
        journal.append(_stream([2.0]))

    assert [r.sequence for r in iter_journal_records(path)] == [0, 1]


def test_checksum_corruption_is_never_auto_repaired(tmp_path):
    path = tmp_path / "corrupt.ssj"
    with ChunkJournal(path) as journal:
        journal.append(_stream([1.0, 2.0]))
    data = bytearray(path.read_bytes())
    data[-1] ^= 0x01
    path.write_bytes(data)

    with pytest.raises(JournalCorruptionError, match="checksum"):
        ChunkJournal(path, repair_trailing_partial=True)


def test_invalid_stc1_payload_with_valid_frame_checksum_is_corruption(tmp_path):
    path = tmp_path / "bad-payload.ssj"
    path.write_bytes(_frame(0, b"not-an-stc1-payload"))

    with pytest.raises(JournalCorruptionError, match="invalid STC1"):
        list(iter_journal_records(path))


def test_bad_magic_and_sequence_gap_fail_closed(tmp_path):
    path = tmp_path / "bad-magic.ssj"
    payload = to_bytes(_stream([1.0]))
    frame = bytearray(_frame(0, payload))
    frame[0] = ord("X")
    path.write_bytes(frame)

    with pytest.raises(JournalCorruptionError, match="magic"):
        list(iter_journal_records(path))

    path.write_bytes(_frame(1, payload))
    with pytest.raises(JournalCorruptionError, match="sequence gap"):
        list(iter_journal_records(path))


def test_payload_size_limit_is_checked_before_reading_payload(tmp_path):
    path = tmp_path / "too-large.ssj"
    payload = to_bytes(_stream([1.0]))
    path.write_bytes(_HEADER.pack(_MAGIC, 0, len(payload)))

    with pytest.raises(JournalCorruptionError, match="exceeds configured maximum"):
        list(iter_journal_records(path, max_payload_bytes=16))

    with pytest.raises(ValueError, match="max_payload_bytes"):
        list(iter_journal_records(path, max_payload_bytes=0))


def test_fsync_failure_marks_writer_unusable_and_exposes_pending_payload(tmp_path, monkeypatch):
    import semtrace.journal as journal_module

    path = tmp_path / "fsync-failure.ssj"
    stream = _stream([1.0, 2.0])
    with ChunkJournal(path) as journal:
        def fail_fsync(_fd):
            raise OSError("simulated disk sync failure")

        monkeypatch.setattr(journal_module.os, "fsync", fail_fsync)
        with pytest.raises(JournalWriteError) as error:
            journal.append(stream)

        assert error.value.sequence == 0
        assert error.value.pending_payload
        with pytest.raises(JournalError, match="reopen and rescan"):
            journal.append(stream)


def test_journal_rejects_non_stream_values_and_non_boolean_repair_flag(tmp_path):
    path = tmp_path / "invalid-arguments.ssj"
    with ChunkJournal(path) as journal:
        with pytest.raises(TypeError, match="EncodedStream"):
            journal.append([1.0, 2.0])
    with pytest.raises(ValueError, match="boolean"):
        ChunkJournal(path, repair_trailing_partial=1)


@pytest.mark.parametrize(
    "tail",
    [
        b"SS",
        _HEADER.pack(_MAGIC, 1, 20) + b"short",
        _HEADER.pack(_MAGIC, 1, 3) + b"abc" + b"\x01",
    ],
)
def test_explicit_repair_truncates_only_an_incomplete_final_component(tmp_path, tail):
    path = tmp_path / "repair-components.ssj"
    with ChunkJournal(path) as journal:
        journal.append(_stream([1.0]))
    valid_size = path.stat().st_size

    with path.open("ab") as file:
        file.write(tail)

    with ChunkJournal(path, repair_trailing_partial=True) as journal:
        assert path.stat().st_size == valid_size
        assert journal.next_sequence == 1


def test_chunk_iterator_output_can_be_appended_and_read_back(tmp_path):
    path = tmp_path / "iterator-integration.ssj"
    source = [0.0, 1.0, 2.0, -1.0, 0.0]
    predicate = Predicate("positive", "gt", 0.0)

    with ChunkJournal(path) as journal:
        sequences = [
            journal.append(chunk).sequence
            for chunk in iter_encode_chunks(
                source,
                [predicate],
                tolerance=0.1,
                max_samples=2,
            )
        ]

    assert sequences == [0, 1, 2]
    records = list(iter_journal_records(path))
    assert [record.stream.length for record in records] == [2, 2, 1]
    recovered_mask = tuple(
        bit
        for record in records
        for bit in query_mask(record.stream, "positive")
    )
    assert recovered_mask == tuple(value > 0.0 for value in source)


def test_oversized_stream_is_rejected_before_a_journal_frame_is_written(tmp_path):
    path = tmp_path / "payload-limit.ssj"
    stream = _stream([1.0, 2.0])
    with ChunkJournal(path, max_payload_bytes=16) as journal:
        with pytest.raises(ValueError, match="exceeds configured maximum"):
            journal.append(stream)
        assert journal.next_sequence == 0
        assert path.stat().st_size == 0


def test_concurrent_appends_on_one_journal_instance_are_serialized(tmp_path):
    path = tmp_path / "concurrent.ssj"
    streams = [_stream([float(value)]) for value in range(12)]

    with ChunkJournal(path) as journal:
        with ThreadPoolExecutor(max_workers=6) as executor:
            returned = list(executor.map(journal.append, streams))
        assert journal.next_sequence == 12

    assert sorted(record.sequence for record in returned) == list(range(12))
    persisted = list(iter_journal_records(path))
    assert [record.sequence for record in persisted] == list(range(12))
    assert [record.stream.length for record in persisted] == [1] * 12



def test_journal_excludes_a_second_process_until_writer_closes(tmp_path):
    path = tmp_path / "process-lock.ssj"
    source_root = str(Path(__file__).resolve().parents[1] / "src")
    env = os.environ.copy()
    env["PYTHONPATH"] = source_root + os.pathsep + env.get("PYTHONPATH", "")

    script = """
import sys
from semtrace import ChunkJournal, JournalLockError

try:
    with ChunkJournal(sys.argv[1]):
        print("OPENED")
except JournalLockError:
    print("LOCKED")
"""

    with ChunkJournal(path) as journal:
        journal.append(_stream([1.0]))
        with pytest.raises(JournalLockError):
            ChunkJournal(path)
        blocked = subprocess.run(
            [sys.executable, "-c", script, str(path)],
            capture_output=True,
            text=True,
            env=env,
            timeout=15,
            check=False,
        )
        assert blocked.returncode == 0, blocked.stderr
        assert blocked.stdout.strip() == "LOCKED"

    opened = subprocess.run(
        [sys.executable, "-c", script, str(path)],
        capture_output=True,
        text=True,
        env=env,
        timeout=15,
        check=False,
    )
    assert opened.returncode == 0, opened.stderr
    assert opened.stdout.strip() == "OPENED"

    assert [record.sequence for record in iter_journal_records(path)] == [0]


def test_process_lock_file_is_persistent_and_normalizes_path_aliases(tmp_path):
    path = tmp_path / "canonical.ssj"
    alias = tmp_path / "." / "canonical.ssj"

    with ChunkJournal(path) as journal:
        lock_path = journal.lock_path
        assert lock_path.exists()
        assert lock_path.stat().st_size == 1
        expected_lock_path = Path(os.path.normcase(str(alias.resolve())) + ".lock")
        assert journal.lock_path == expected_lock_path

    assert lock_path.exists()
