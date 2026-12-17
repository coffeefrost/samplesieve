import math, pytest
from semtrace import Predicate, encode, decode_numeric, query_mask, verify, to_bytes, from_bytes

def test_exact_mask_survives_smoothing():
    xs=[0,1,2,9,2,1,0]; s=encode(xs,[Predicate("alarm","ge",8)],10)
    assert query_mask(s,"alarm")==tuple(x>=8 for x in xs)
    assert verify(s,xs)["passed"]

def test_error_bound():
    xs=[math.sin(i/5) for i in range(100)]; s=encode(xs,[],.03)
    assert verify(s,xs)["numeric_bound_ok"]

def test_roundtrip_and_corruption():
    xs=[1,2,10,2,1]; s=encode(xs,[Predicate("hot","gt",5)],20)
    b=to_bytes(s); r=from_bytes(b)
    assert query_mask(r,"hot")==query_mask(s,"hot")
    assert to_bytes(r)==b
    damaged=bytearray(b); damaged[-5]^=1
    with pytest.raises(ValueError,match="checksum"): from_bytes(damaged)

def test_empty_and_invalid():
    assert decode_numeric(encode([],[],0))==[]
    with pytest.raises(ValueError): encode([float("nan")],[],1)
