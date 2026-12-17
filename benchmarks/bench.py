"""Reproducible synthetic benchmark; not a scientific performance claim."""
import math, random, struct, time, zlib
from semtrace import Predicate, encode, to_bytes, verify

def main():
    n=4096
    smooth=[20+3*math.sin(i/120)+.5*math.sin(i/17) for i in range(n)]
    spikes=smooth.copy()
    for i in (511,1537,3001): spikes[i]+=40
    rng=random.Random(173); noise=[rng.uniform(-10,10) for _ in range(n)]
    print("dataset,anchors,raw_bytes,semtrace_bytes,zlib_raw,zlib_semtrace,verified")
    for name,xs,tol in (("smooth",smooth,.15),("spikes",spikes,.15),("noise",noise,.5)):
        raw=struct.pack(f">{n}d",*xs); t=time.perf_counter()
        s=encode(xs,[Predicate("above_zero","gt",0)],tol); elapsed=(time.perf_counter()-t)*1000
        blob=to_bytes(s)
        print(f"{name},{len(s.anchors)},{len(raw)},{len(blob)},{len(zlib.compress(raw))},{len(zlib.compress(blob))},{verify(s,xs)['passed']} ({elapsed:.2f} ms)")
if __name__=="__main__": main()
