import array

import pytest

from semtrace import from_bytes
import semtrace.core as core


def test_parser_checks_memoryview_nbytes_before_copy(monkeypatch):
    # len(view) is 2, but the view exposes 16 bytes.
    view = memoryview(array.array("Q", [0, 0]))
    assert len(view) == 2
    assert view.nbytes == 16

    monkeypatch.setattr(core, "_MAX_CONTAINER_BYTES", 15)
    with pytest.raises(ValueError, match="container exceeds maximum"):
        from_bytes(view)


def test_parser_rejects_non_bytes_like_input():
    with pytest.raises(TypeError, match="bytes-like"):
        from_bytes(123)
