"""Append-only local journal for independently checksummed STC1 chunks.

The journal is a single-writer local file format. It detects torn final writes
and corruption; it is not a replicated log, cross-process locking protocol,
or production historian.
"""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import struct
from threading import Lock
from typing import BinaryIO, Iterator
import zlib

from .core import EncodedStream, from_bytes, to_bytes

_MAGIC = b"SSJ1"
_HEADER = struct.Struct(">4sQI")
_CHECKSUM = struct.Struct(">I")
_MAX_PAYLOAD_BYTES = 64 * 1024 * 1024


class JournalError(Exception):
    """Base class for journal format, recovery, and write failures."""


class JournalCorruptionError(JournalError):
    """A complete journal frame is malformed, out of sequence, or corrupt."""

    def __init__(self, message: str, *, offset: int, sequence: int | None = None) -> None:
        super().__init__(message)
        self.offset = offset
        self.sequence = sequence


class IncompleteJournalError(JournalError):
    """The final journal frame is truncated and cannot be treated as committed."""

    def __init__(
        self,
        message: str,
        *,
        valid_end_offset: int,
        frame_sequence: int,
        component: str,
        expected_bytes: int,
        actual_bytes: int,
    ) -> None:
        super().__init__(message)
        self.valid_end_offset = valid_end_offset
        self.frame_sequence = frame_sequence
        self.component = component
        self.expected_bytes = expected_bytes
        self.actual_bytes = actual_bytes


class JournalWriteError(JournalError):
    """A frame write or fsync failed; reopen and inspect before retrying."""

    def __init__(
        self,
        message: str,
        *,
        sequence: int,
        pending_payload: bytes,
    ) -> None:
        super().__init__(message)
        self.sequence = sequence
        self.pending_payload = pending_payload


@dataclass(frozen=True)
class JournalRecord:
    """One validated journal entry. Offsets refer to the containing journal file."""

    sequence: int
    stream: EncodedStream
    offset: int
    payload_size: int


def _validate_payload_limit(max_payload_bytes: int) -> int:
    if (
        isinstance(max_payload_bytes, bool)
        or not isinstance(max_payload_bytes, int)
        or not 1 <= max_payload_bytes <= _MAX_PAYLOAD_BYTES
    ):
        raise ValueError(
            f"max_payload_bytes must be an integer between 1 and {_MAX_PAYLOAD_BYTES}"
        )
    return max_payload_bytes


def _iter_records(file: BinaryIO, max_payload_bytes: int) -> Iterator[JournalRecord]:
    expected_sequence = 0
    while True:
        frame_offset = file.tell()
        header = file.read(_HEADER.size)
        if not header:
            return
        if len(header) != _HEADER.size:
            raise IncompleteJournalError(
                "incomplete final journal header",
                valid_end_offset=frame_offset,
                frame_sequence=expected_sequence,
                component="header",
                expected_bytes=_HEADER.size,
                actual_bytes=len(header),
            )

        magic, sequence, payload_size = _HEADER.unpack(header)
        if magic != _MAGIC:
            raise JournalCorruptionError(
                "invalid journal frame magic",
                offset=frame_offset,
                sequence=sequence,
            )
        if sequence != expected_sequence:
            raise JournalCorruptionError(
                f"journal sequence gap: expected {expected_sequence}, found {sequence}",
                offset=frame_offset,
                sequence=sequence,
            )
        if payload_size > max_payload_bytes:
            raise JournalCorruptionError(
                f"journal payload size {payload_size} exceeds configured maximum {max_payload_bytes}",
                offset=frame_offset,
                sequence=sequence,
            )

        payload = file.read(payload_size)
        if len(payload) != payload_size:
            raise IncompleteJournalError(
                "incomplete final journal payload",
                valid_end_offset=frame_offset,
                frame_sequence=sequence,
                component="payload",
                expected_bytes=payload_size,
                actual_bytes=len(payload),
            )

        checksum_bytes = file.read(_CHECKSUM.size)
        if len(checksum_bytes) != _CHECKSUM.size:
            raise IncompleteJournalError(
                "incomplete final journal checksum",
                valid_end_offset=frame_offset,
                frame_sequence=sequence,
                component="checksum",
                expected_bytes=_CHECKSUM.size,
                actual_bytes=len(checksum_bytes),
            )

        stored_checksum = _CHECKSUM.unpack(checksum_bytes)[0]
        calculated_checksum = zlib.crc32(header + payload) & 0xFFFFFFFF
        if stored_checksum != calculated_checksum:
            raise JournalCorruptionError(
                "journal frame checksum mismatch",
                offset=frame_offset,
                sequence=sequence,
            )

        try:
            stream = from_bytes(payload)
        except (TypeError, ValueError, OverflowError, struct.error) as exc:
            raise JournalCorruptionError(
                "journal frame contains an invalid STC1 payload",
                offset=frame_offset,
                sequence=sequence,
            ) from exc

        yield JournalRecord(
            sequence=sequence,
            stream=stream,
            offset=frame_offset,
            payload_size=payload_size,
        )
        expected_sequence += 1


def iter_journal_records(
    path: str | os.PathLike[str],
    *,
    max_payload_bytes: int = _MAX_PAYLOAD_BYTES,
) -> Iterator[JournalRecord]:
    """Read complete, validated records in sequence order.

    A truncated final frame raises IncompleteJournalError. The reader never
    silently discards bytes or automatically repairs a journal.
    """
    limit = _validate_payload_limit(max_payload_bytes)
    with open(path, "rb") as file:
        yield from _iter_records(file, limit)


class ChunkJournal:
    """Append validated STC1 frames to one local file using one writer.

    Existing frames are scanned and validated on open. An incomplete trailing
    frame is rejected unless repair_trailing_partial=True, in which case only
    that final incomplete frame is truncated to the last fully validated
    frame boundary and fsynced. Complete corruption is never auto-repaired.

    Use one writer instance per path. Appends through that instance are
    serialized across threads; cross-process locking is not implemented.
    Each append flushes and fsyncs the file before returning.
    """

    def __init__(
        self,
        path: str | os.PathLike[str],
        *,
        max_payload_bytes: int = _MAX_PAYLOAD_BYTES,
        repair_trailing_partial: bool = False,
    ) -> None:
        self.path = Path(path)
        self.max_payload_bytes = _validate_payload_limit(max_payload_bytes)
        if not isinstance(repair_trailing_partial, bool):
            raise ValueError("repair_trailing_partial must be a boolean")

        self._lock = Lock()
        self._file = open(self.path, "a+b")
        self._closed = False
        self._failed = False
        self._next_sequence = 0
        self._valid_end_offset = 0

        try:
            self._file.seek(0)
            for record in _iter_records(self._file, self.max_payload_bytes):
                self._next_sequence = record.sequence + 1
                self._valid_end_offset = self._file.tell()
        except IncompleteJournalError as exc:
            if not repair_trailing_partial:
                self._file.close()
                self._closed = True
                raise
            try:
                self._file.truncate(exc.valid_end_offset)
                self._file.flush()
                os.fsync(self._file.fileno())
                self._valid_end_offset = exc.valid_end_offset
                self._next_sequence = exc.frame_sequence
            except OSError as repair_error:
                self._file.close()
                self._closed = True
                raise JournalError("failed to repair incomplete trailing journal frame") from repair_error
        except Exception:
            self._file.close()
            self._closed = True
            raise

        self._file.seek(0, os.SEEK_END)
        if self._file.tell() != self._valid_end_offset:
            self._file.close()
            self._closed = True
            raise JournalError("journal scan did not end at the file boundary")

    @property
    def next_sequence(self) -> int:
        """Sequence number that the next successful append will receive."""
        with self._lock:
            return self._next_sequence

    def append(self, stream: EncodedStream) -> JournalRecord:
        """Append one complete STC1 payload and fsync before returning.

        Calls through this instance are serialized across threads. Separate
        writer instances or processes must not append to the same path.
        """
        with self._lock:
            return self._append_locked(stream)

    def _append_locked(self, stream: EncodedStream) -> JournalRecord:
        """Append while holding the instance lock."""
        if self._closed:
            raise JournalError("journal is closed")
        if self._failed:
            raise JournalError(
                "journal writer is unusable after a previous write/fsync failure; reopen and rescan"
            )
        if not isinstance(stream, EncodedStream):
            raise TypeError("stream must be an EncodedStream")

        payload = to_bytes(stream)
        if len(payload) > self.max_payload_bytes:
            raise ValueError(
                f"STC1 payload size {len(payload)} exceeds configured maximum {self.max_payload_bytes}"
            )

        sequence = self._next_sequence
        header = _HEADER.pack(_MAGIC, sequence, len(payload))
        checksum = _CHECKSUM.pack(zlib.crc32(header + payload) & 0xFFFFFFFF)
        frame = header + payload + checksum

        try:
            self._file.seek(0, os.SEEK_END)
            frame_offset = self._file.tell()
            written = self._file.write(frame)
            if written != len(frame):
                raise OSError(f"short journal write: wrote {written} of {len(frame)} bytes")
            self._file.flush()
            os.fsync(self._file.fileno())
        except Exception as exc:
            self._failed = True
            raise JournalWriteError(
                "journal append was not confirmed durable; reopen and inspect before retrying",
                sequence=sequence,
                pending_payload=payload,
            ) from exc

        self._next_sequence += 1
        self._valid_end_offset = frame_offset + len(frame)
        return JournalRecord(
            sequence=sequence,
            stream=stream,
            offset=frame_offset,
            payload_size=len(payload),
        )

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self._file.close()
                self._closed = True

    def __enter__(self) -> ChunkJournal:
        with self._lock:
            if self._closed:
                raise JournalError("journal is closed")
            return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()
