"""SemTrace reference codec: bounded-error numeric anchors + exact predicate masks."""
from __future__ import annotations
from dataclasses import dataclass
import json, math, struct, zlib

@dataclass(frozen=True)
class Predicate:
    name: str
    op: str
    value: float
    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name.strip(): raise ValueError("predicate name must be non-empty")
        if self.op not in {"gt", "ge", "lt", "le", "eq"}: raise ValueError("unsupported predicate operator")
        v = float(self.value)
        if not math.isfinite(v): raise ValueError("predicate threshold must be finite")
        object.__setattr__(self, "value", v)
    def evaluate(self, x):
        return {"gt": x > self.value, "ge": x >= self.value, "lt": x < self.value, "le": x <= self.value, "eq": x == self.value}[self.op]

@dataclass(frozen=True)
class EncodedStream:
    length: int
    anchors: tuple
    predicates: tuple
    masks: tuple
    tolerance: float

def _interp(a, b, i):
    ia, va = a; ib, vb = b
    if ia == ib: return va
    return va + (vb-va) * ((i-ia)/(ib-ia))

def encode(samples, predicates=(), tolerance=0.0):
    xs = tuple(float(x) for x in samples); tol = float(tolerance)
    if not math.isfinite(tol) or tol < 0: raise ValueError("tolerance must be finite and non-negative")
    if any(not math.isfinite(x) for x in xs): raise ValueError("samples must be finite")
    ps = tuple(predicates)
    if any(not isinstance(p, Predicate) for p in ps): raise TypeError("predicates must be Predicate objects")
    if len({p.name for p in ps}) != len(ps): raise ValueError("predicate names must be unique")
    anchors = []
    if xs:
        chosen = {0, len(xs)-1}; stack = [(0, len(xs)-1)]
        while stack:
            lo, hi = stack.pop()
            if hi-lo <= 1: continue
            worst_i, worst_err = None, -1.0
            for i in range(lo+1, hi):
                err = abs(xs[i] - _interp((lo,xs[lo]), (hi,xs[hi]), i))
                if err > worst_err: worst_i, worst_err = i, err
            if worst_err > tol:
                chosen.add(worst_i); stack.extend([(lo,worst_i),(worst_i,hi)])
        anchors = [(i,xs[i]) for i in sorted(chosen)]
    masks = tuple((p.name, tuple(p.evaluate(x) for x in xs)) for p in ps)
    stream = EncodedStream(len(xs), tuple(anchors), ps, masks, tol)
    if not verify(stream, xs)["passed"]: raise RuntimeError("internal error-bound verification failed")
    return stream

def decode_numeric(stream):
    if not stream.length: return []
    out = [0.0]*stream.length
    for (a,va),(b,vb) in zip(stream.anchors, stream.anchors[1:]):
        for i in range(a,b+1): out[i] = _interp((a,va),(b,vb),i)
    if len(stream.anchors)==1: out[0]=stream.anchors[0][1]
    return out

def query_mask(stream, name):
    for key, mask in stream.masks:
        if key == name: return mask
    raise KeyError(name)

def verify(stream, original):
    xs = tuple(float(x) for x in original)
    if len(xs) != stream.length: raise ValueError("original length mismatch")
    decoded = decode_numeric(stream)
    err = max((abs(a-b) for a,b in zip(xs,decoded)), default=0.0)
    exact = all(mask == tuple(p.evaluate(x) for x in xs) for p in stream.predicates for name,mask in stream.masks if name == p.name)
    anchors_ok = all(xs[i] == v for i,v in stream.anchors)
    return {"numeric_max_error": err, "numeric_bound_ok": err <= stream.tolerance + 1e-12, "predicate_masks_exact": exact, "anchors_exact": anchors_ok, "passed": err <= stream.tolerance + 1e-12 and exact and anchors_ok}

_MAGIC=b"STC1"; _HEAD=struct.Struct(">4sQIdII"); _ANCH=struct.Struct(">Qd"); _CRC=struct.Struct(">I")
def to_bytes(s):
    meta=json.dumps([{"name":p.name,"op":p.op,"value":p.value} for p in s.predicates],separators=(",",":"),ensure_ascii=False).encode()
    bmask=(s.length+7)//8; packed=bytearray()
    for _,mask in s.masks:
        buf=bytearray(bmask)
        for i,v in enumerate(mask):
            if v: buf[i//8] |= 1 << (7-i%8)
        packed.extend(buf)
    head=_HEAD.pack(_MAGIC,s.length,len(s.anchors),s.tolerance,len(meta),len(packed))
    body=head+b"".join(_ANCH.pack(i,v) for i,v in s.anchors)+meta+bytes(packed)
    return body+_CRC.pack(zlib.crc32(body)&0xffffffff)

def from_bytes(data):
    raw=bytes(data)
    if len(raw)<_HEAD.size+4: raise ValueError("truncated container")
    magic,n,ac,tol,ml,bl=_HEAD.unpack_from(raw)
    if magic!=_MAGIC: raise ValueError("unknown format version")
    expected=_HEAD.size+ac*_ANCH.size+ml+bl+4
    if len(raw)!=expected: raise ValueError("container length mismatch")
    if _CRC.unpack(raw[-4:])[0] != zlib.crc32(raw[:-4])&0xffffffff: raise ValueError("checksum mismatch")
    off=_HEAD.size; anchors=tuple(_ANCH.unpack_from(raw,off+i*_ANCH.size) for i in range(ac)); off+=ac*_ANCH.size
    try: meta=json.loads(raw[off:off+ml]); off+=ml; ps=tuple(Predicate(x["name"],x["op"],x["value"]) for x in meta)
    except Exception as e: raise ValueError("invalid predicate metadata") from e
    if len({p.name for p in ps})!=len(ps): raise ValueError("duplicate predicate names")
    per=(n+7)//8
    if bl!=per*len(ps): raise ValueError("invalid mask section length")
    masks=[]
    for j,p in enumerate(ps):
        chunk=raw[off+j*per:off+(j+1)*per]
        if n%8 and chunk and chunk[-1]&((1<<(8-n%8))-1): raise ValueError("non-zero padding")
        masks.append((p.name,tuple(bool(chunk[i//8]&(1<<(7-i%8))) for i in range(n))))
    s=EncodedStream(n,anchors,ps,tuple(masks),tol)
    if n==0 and anchors or n and (not anchors or anchors[0][0]!=0 or anchors[-1][0]!=n-1): raise ValueError("invalid anchor endpoints")
    if any(a[0]>=b[0] for a,b in zip(anchors,anchors[1:])): raise ValueError("invalid anchor order")
    if not math.isfinite(tol) or tol<0 or any(not math.isfinite(v) for _,v in anchors): raise ValueError("invalid numeric metadata")
    return s
