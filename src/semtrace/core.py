"""Semantic-preserving compression for sampled numeric streams.

SemTrace stores a bounded-error piecewise-linear trace alongside exact,
bit-packed truth masks for explicitly registered predicates.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence
import json
import math
import struct
import zlib

_MAGIC = b"STC1"
# Defensive in-memory limit: prevents tiny malicious containers from declaring
# enormous sample counts that would trigger multi-gigabyte allocations on decode.
_MAX_SAMPLES = 1_000_000
_MAX_PREDICATES = 256
# Bound decoded Python Boolean-mask cells, not only packed bytes. A packed
# 32 MiB mask section can expand to multiple GiB of Python tuple references.
_MAX_TOTAL_MASK_BITS = 4_000_000
_MAX_PREDICATE_NAME_LENGTH = 1_024
_MAX_METADATA_BYTES = 1_048_576
_MAX_CONTAINER_BYTES = 64 * 1024 * 1024
# Deterministic work ceiling prevents adversarial inputs from triggering the
# subdivision algorithm's quadratic worst case for an unbounded time.
_MAX_ENCODE_COMPARISONS = 50_000_000
_HEADER = struct.Struct(">4sQIdII")
_ANCHOR = struct.Struct(">Qd")
_CRC = struct.Struct(">I")
_OPS = {"gt", "ge", "lt", "le", "eq"}


def _error_for_tolerance_check(left: float, right: float, tolerance: float) -> float:
    """Return a comparison value that cannot falsely pass the supplied tolerance.

    Subtraction of two finite binary64 values can round down to a tolerance
    even when their exact represented-value difference is slightly larger.
    Only that ambiguous equality case needs an integer-ratio comparison.
    """
    error = abs(left - right)
    if error != tolerance:
        return error

    left_num, left_den = left.as_integer_ratio()
    right_num, right_den = right.as_integer_ratio()
    tolerance_num, tolerance_den = tolerance.as_integer_ratio()
    common_den = max(left_den, right_den, tolerance_den)
    exact_difference = abs(
        left_num * (common_den // left_den)
        - right_num * (common_den // right_den)
    )
    exact_tolerance = tolerance_num * (common_den // tolerance_den)
    if exact_difference > exact_tolerance:
        return math.nextafter(error, math.inf)
    return error


def _is_finite_number(value: object) -> bool:
    """Return whether value is a finite real number without leaking type/overflow errors."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except (OverflowError, TypeError):
        return False


@dataclass(frozen=True)
class Predicate:
    name: str
    op: str
    value: float

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("predicate name must be a non-empty string")
        if len(self.name) > _MAX_PREDICATE_NAME_LENGTH:
            raise ValueError(f"predicate name exceeds maximum length {_MAX_PREDICATE_NAME_LENGTH}")
        try:
            self.name.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise ValueError("predicate name must be valid UTF-8 text") from exc
        if not isinstance(self.op, str) or self.op not in _OPS:
            raise ValueError(f"unsupported predicate operator: {self.op}")
        if isinstance(self.value, (bool, str, bytes, bytearray)):
            raise ValueError("predicate threshold must be a finite number")
        try:
            threshold = float(self.value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("predicate threshold must be a finite number") from exc
        if not math.isfinite(threshold):
            raise ValueError("predicate threshold must be finite")
        object.__setattr__(self, "value", threshold)

    def evaluate(self, x: float) -> bool:
        if self.op == "gt": return x > self.value
        if self.op == "ge": return x >= self.value
        if self.op == "lt": return x < self.value
        if self.op == "le": return x <= self.value
        return x == self.value


@dataclass(frozen=True)
class EncodedStream:
    length: int
    anchors: tuple[tuple[int, float], ...]
    predicates: tuple[Predicate, ...]
    masks: tuple[tuple[str, tuple[bool, ...]], ...]
    max_error_bound: float

    def to_bytes(self) -> bytes:
        return to_bytes(self)

    @classmethod
    def from_bytes(cls, data: bytes | bytearray | memoryview) -> "EncodedStream":
        return from_bytes(data)

    def as_dict(self) -> dict:
        _validate_stream(self)
        return {
            "format": "semtrace/1",
            "length": self.length,
            "anchors": [[i, v] for i, v in self.anchors],
            "predicates": [{"name": p.name, "op": p.op, "value": p.value} for p in self.predicates],
            "masks": {name: list(mask) for name, mask in self.masks},
            "max_error_bound": self.max_error_bound,
        }


def _normalize_sample(value: object) -> float:
    """Convert one accepted sample to binary64 using the encoder's input rules."""
    if isinstance(value, (bool, str, bytes, bytearray)):
        raise ValueError("values must all be finite numbers")
    try:
        numeric_value = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("values must all be finite numbers") from exc
    if not math.isfinite(numeric_value):
        raise ValueError("values must all be finite")
    return numeric_value


def _interpolate(n: int, anchors: Sequence[tuple[int, float]]) -> list[float]:
    if n == 0:
        return []
    if len(anchors) == 1:
        return [anchors[0][1]] * n
    out = [0.0] * n
    for (i0, v0), (i1, v1) in zip(anchors, anchors[1:]):
        span = i1 - i0
        for i in range(i0, i1 + 1):
            fraction = (i - i0) / span
            # Convex weighted sum avoids overflowing (v1 - v0) when
            # finite endpoints have large opposite signs.
            out[i] = v0 * (1.0 - fraction) + v1 * fraction
    return out


def encode(values: Iterable[float], predicates: Iterable[Predicate] = (), tolerance: float = 0.0) -> EncodedStream:
    """Encode values with a piecewise-linear error budget and exact predicate masks."""
    # Consume at most MAX_SAMPLES + 1 values so oversized or unbounded
    # iterables cannot be fully materialized before the resource check.
    xs: list[float] = []
    for value in values:
        if len(xs) >= _MAX_SAMPLES:
            raise ValueError(f"sample count exceeds maximum {_MAX_SAMPLES}")
        xs.append(_normalize_sample(value))
    ps_list: list[Predicate] = []
    for predicate in predicates:
        if len(ps_list) >= _MAX_PREDICATES:
            raise ValueError(f"predicate count exceeds maximum {_MAX_PREDICATES}")
        ps_list.append(predicate)
    ps = tuple(ps_list)
    if isinstance(tolerance, (bool, str, bytes, bytearray)):
        raise ValueError("tolerance must be finite and non-negative")
    try:
        tolerance = float(tolerance)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("tolerance must be finite and non-negative") from exc
    if tolerance < 0 or not math.isfinite(tolerance):
        raise ValueError("tolerance must be finite and non-negative")
    if any(not isinstance(p, Predicate) for p in ps):
        raise TypeError("predicates must contain Predicate instances")
    _check_mask_budget(len(xs), len(ps))
    if len({p.name for p in ps}) != len(ps):
        raise ValueError("predicate names must be unique")
    if not xs:
        return EncodedStream(0, (), ps, tuple((p.name, ()) for p in ps), tolerance)

    keep = {0, len(xs) - 1}
    stack = [(0, len(xs) - 1)]
    comparisons = 0
    while stack:
        left, right = stack.pop()
        if right - left <= 1:
            continue
        a, b = xs[left], xs[right]
        worst_i, worst_err = -1, -1.0
        for i in range(left + 1, right):
            comparisons += 1
            if comparisons > _MAX_ENCODE_COMPARISONS:
                raise ValueError(
                    f"encoding work exceeds maximum {_MAX_ENCODE_COMPARISONS} sample comparisons"
                )
            fraction = (i - left) / (right - left)
            estimate = a * (1.0 - fraction) + b * fraction
            err = _error_for_tolerance_check(xs[i], estimate, tolerance)
            if err > worst_err:
                worst_i, worst_err = i, err
        if worst_err > tolerance:
            keep.add(worst_i)
            stack.append((left, worst_i))
            stack.append((worst_i, right))

    anchors = tuple((i, xs[i]) for i in sorted(keep))
    masks = tuple((p.name, tuple(p.evaluate(x) for x in xs)) for p in ps)
    return EncodedStream(len(xs), anchors, ps, masks, tolerance)


def decode_numeric(stream: EncodedStream) -> list[float]:
    """Return approximate numeric reconstruction."""
    _validate_stream(stream)
    return _interpolate(stream.length, stream.anchors)


def _query_mask_unchecked(
    stream: EncodedStream, predicate_name: str
) -> tuple[bool, ...]:
    for name, mask in stream.masks:
        if name == predicate_name:
            return mask
    raise KeyError(predicate_name)


def query_mask(stream: EncodedStream, predicate_name: str) -> tuple[bool, ...]:
    """Return the exact original truth sequence for a registered predicate."""
    _validate_stream(stream)
    return _query_mask_unchecked(stream, predicate_name)


def verify(stream: EncodedStream, original: Sequence[float]) -> dict:
    """Verify structure, anchor integrity, exact masks, and numeric error."""
    _validate_stream(stream)
    if len(original) != stream.length:
        raise ValueError("original length does not match encoded stream")
    if any(isinstance(x, (bool, str, bytes, bytearray)) for x in original):
        raise ValueError("original values must all be finite numbers")
    try:
        xs = [float(x) for x in original]
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("original values must all be finite numbers") from exc
    if any(not math.isfinite(x) for x in xs):
        raise ValueError("original values must all be finite numbers")
    reconstructed = decode_numeric(stream)
    max_error = max(
        (
            _error_for_tolerance_check(a, b, stream.max_error_bound)
            for a, b in zip(xs, reconstructed)
        ),
        default=0.0,
    )
    predicate_ok = all(_query_mask_unchecked(stream, p.name) == tuple(p.evaluate(x) for x in xs) for p in stream.predicates)
    anchors_ok = all(xs[i] == value for i, value in stream.anchors)
    bound_ok = max_error <= stream.max_error_bound
    return {
        "numeric_max_error": max_error,
        "numeric_bound_ok": bound_ok,
        "predicate_masks_exact": predicate_ok,
        "anchors_exact": anchors_ok,
        "passed": predicate_ok and anchors_ok and bound_ok,
    }


def _check_mask_budget(sample_count: int, predicate_count: int) -> None:
    if sample_count * predicate_count > _MAX_TOTAL_MASK_BITS:
        raise ValueError(
            f"total predicate mask cells exceed maximum {_MAX_TOTAL_MASK_BITS}"
        )




def _is_valid_utf8(value: str) -> bool:
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True

def _validate_stream(stream: EncodedStream) -> None:
    if not isinstance(stream, EncodedStream):
        raise TypeError("expected EncodedStream")
    if not isinstance(stream.length, int) or isinstance(stream.length, bool) or stream.length < 0 or stream.length > _MAX_SAMPLES:
        raise ValueError(f"invalid stream length (maximum {_MAX_SAMPLES})")
    if not _is_finite_number(stream.max_error_bound) or stream.max_error_bound < 0:
        raise ValueError("invalid error bound")
    if not isinstance(stream.anchors, (tuple, list)):
        raise ValueError("anchors must be a sequence")
    if stream.length == 0:
        if stream.anchors:
            raise ValueError("empty stream cannot contain anchors")
    else:
        expected_anchor_count = 1 if stream.length == 1 else 2
        if len(stream.anchors) < expected_anchor_count:
            raise ValueError("non-empty stream requires first and last anchors")
        if any(not isinstance(anchor, (tuple, list)) or len(anchor) != 2 for anchor in stream.anchors):
            raise ValueError("each anchor must contain an index and value")
        indices = [anchor[0] for anchor in stream.anchors]
        values = [anchor[1] for anchor in stream.anchors]
        if indices[0] != 0 or indices[-1] != stream.length - 1:
            raise ValueError("anchors must include both endpoints")
        if any(not isinstance(i, int) or isinstance(i, bool) or i < 0 or i >= stream.length for i in indices):
            raise ValueError("anchor index out of range")
        if any(a >= b for a, b in zip(indices, indices[1:])):
            raise ValueError("anchor indices must be strictly increasing")
        if any(not _is_finite_number(value) for value in values):
            raise ValueError("anchor values must be finite numbers")
    if not isinstance(stream.predicates, (tuple, list)):
        raise ValueError("predicates must be a sequence")
    if len(stream.predicates) > _MAX_PREDICATES:
        raise ValueError(f"predicate count exceeds maximum {_MAX_PREDICATES}")
    _check_mask_budget(stream.length, len(stream.predicates))
    if any(not isinstance(p, Predicate) for p in stream.predicates):
        raise ValueError("invalid predicate metadata")
    for predicate in stream.predicates:
        if (
            not isinstance(predicate.name, str)
            or not predicate.name.strip()
            or len(predicate.name) > _MAX_PREDICATE_NAME_LENGTH
            or not _is_valid_utf8(predicate.name)
            or not isinstance(predicate.op, str)
            or predicate.op not in _OPS
            or not isinstance(predicate.value, float)
            or not math.isfinite(predicate.value)
        ):
            raise ValueError("invalid predicate metadata")
    names = [p.name for p in stream.predicates]
    if len(set(names)) != len(names):
        raise ValueError("predicate names must be unique")
    if not isinstance(stream.masks, (tuple, list)):
        raise ValueError("masks must be a sequence")
    if any(not isinstance(entry, (tuple, list)) or len(entry) != 2 for entry in stream.masks):
        raise ValueError("each mask entry must contain a name and mask")
    if any(not isinstance(name, str) for name, _ in stream.masks):
        raise ValueError("mask names must be strings")
    if len(stream.masks) != len(names) or {n for n, _ in stream.masks} != set(names):
        raise ValueError("predicate metadata and masks do not match")
    if any(
        not isinstance(mask, (tuple, list))
        or len(mask) != stream.length
        or any(type(bit) is not bool for bit in mask)
        for _, mask in stream.masks
    ):
        raise ValueError("invalid predicate mask")


def _pack_mask(mask: Sequence[bool]) -> bytes:
    out = bytearray((len(mask) + 7) // 8)
    for i, bit in enumerate(mask):
        if bit:
            out[i // 8] |= 1 << (7 - (i % 8))
    return bytes(out)


def _unpack_mask(data: bytes, length: int) -> tuple[bool, ...]:
    return tuple(bool(data[i // 8] & (1 << (7 - (i % 8)))) for i in range(length))


def to_bytes(stream: EncodedStream) -> bytes:
    """Encode an EncodedStream as a portable binary container with CRC-32."""
    _validate_stream(stream)
    metadata = json.dumps(
        [{"name": p.name, "op": p.op, "value": p.value} for p in stream.predicates],
        separators=(",", ":"), ensure_ascii=False, allow_nan=False,
    ).encode("utf-8")
    if len(metadata) > _MAX_METADATA_BYTES:
        raise ValueError(f"predicate metadata exceeds maximum {_MAX_METADATA_BYTES} bytes")
    masks_by_name = {name: mask for name, mask in stream.masks}
    packed = b"".join(_pack_mask(masks_by_name[predicate.name]) for predicate in stream.predicates)
    header = _HEADER.pack(_MAGIC, stream.length, len(stream.anchors), stream.max_error_bound, len(metadata), len(packed))
    anchors = b"".join(_ANCHOR.pack(i, value) for i, value in stream.anchors)
    body = header + anchors + metadata + packed
    return body + _CRC.pack(zlib.crc32(body) & 0xffffffff)


def _unique_json_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Build a JSON object while rejecting ambiguous duplicate keys."""
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def from_bytes(data: bytes | bytearray | memoryview) -> EncodedStream:
    """Parse and validate a SemTrace v1 binary container."""
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise TypeError("container data must be bytes-like")
    # memoryview.__len__ counts elements, not bytes. Check nbytes before
    # copying so a view over wide elements cannot bypass the allocation cap.
    input_size = data.nbytes if isinstance(data, memoryview) else len(data)
    if input_size > _MAX_CONTAINER_BYTES:
        raise ValueError(f"container exceeds maximum {_MAX_CONTAINER_BYTES} bytes")
    raw = data.tobytes() if isinstance(data, memoryview) else bytes(data)
    if len(raw) < _HEADER.size + _CRC.size:
        raise ValueError("truncated SemTrace container")
    magic, length, anchor_count, tolerance, metadata_len, mask_len = _HEADER.unpack_from(raw)
    if magic != _MAGIC:
        raise ValueError("unknown SemTrace format or version")
    if length > _MAX_SAMPLES:
        raise ValueError(f"invalid stream length (maximum {_MAX_SAMPLES})")
    if anchor_count > length:
        raise ValueError("anchor count cannot exceed sample count")
    if metadata_len > _MAX_METADATA_BYTES:
        raise ValueError(f"predicate metadata exceeds maximum {_MAX_METADATA_BYTES} bytes")
    max_mask_bytes = _MAX_PREDICATES * ((length + 7) // 8)
    if mask_len > max_mask_bytes:
        raise ValueError("predicate mask section exceeds resource limit")
    expected = _HEADER.size + anchor_count * _ANCHOR.size + metadata_len + mask_len + _CRC.size
    if len(raw) != expected:
        raise ValueError("container length does not match header")
    stored_crc, = _CRC.unpack(raw[-_CRC.size:])
    if zlib.crc32(raw[:-_CRC.size]) & 0xffffffff != stored_crc:
        raise ValueError("SemTrace checksum mismatch")
    offset = _HEADER.size
    anchors = tuple(_ANCHOR.unpack_from(raw, offset + i * _ANCHOR.size) for i in range(anchor_count))
    offset += anchor_count * _ANCHOR.size
    try:
        meta = json.loads(
            raw[offset:offset + metadata_len].decode("utf-8"),
            object_pairs_hook=_unique_json_object,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError) as exc:
        raise ValueError("invalid predicate metadata") from exc
    offset += metadata_len
    if not isinstance(meta, list):
        raise ValueError("predicate metadata must be a list")
    if len(meta) > _MAX_PREDICATES:
        raise ValueError(f"predicate count exceeds maximum {_MAX_PREDICATES}")
    _check_mask_budget(length, len(meta))
    try:
        for item in meta:
            if not isinstance(item, dict) or set(item) != {"name", "op", "value"}:
                raise ValueError("predicate entries must contain exactly name, op, and value")
            if not isinstance(item["name"], str) or not isinstance(item["op"], str):
                raise ValueError("predicate name and operator must be strings")
            if isinstance(item["value"], bool) or not isinstance(item["value"], (int, float)):
                raise ValueError("predicate threshold must be a JSON number")
        predicates = tuple(Predicate(item["name"], item["op"], item["value"]) for item in meta)
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise ValueError("invalid predicate metadata") from exc
    if len({p.name for p in predicates}) != len(predicates):
        raise ValueError("predicate names must be unique")
    bytes_per_mask = (length + 7) // 8
    if mask_len != bytes_per_mask * len(predicates):
        raise ValueError("predicate mask section has invalid length")
    masks = []
    for i, predicate in enumerate(predicates):
        chunk = raw[offset + i * bytes_per_mask:offset + (i + 1) * bytes_per_mask]
        if length % 8 and chunk and (chunk[-1] & ((1 << (8 - (length % 8))) - 1)):
            raise ValueError("non-zero padding bits in predicate mask")
        masks.append((predicate.name, _unpack_mask(chunk, length)))
    stream = EncodedStream(length, anchors, predicates, tuple(masks), tolerance)
    _validate_stream(stream)
    return stream
