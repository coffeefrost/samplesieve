import math
from .core import Predicate, encode, decode_numeric, query_mask, to_bytes, from_bytes
def main():
    xs=[65+.3*math.sin(i/4) for i in range(40)]; xs[19]=91.5
    s=encode(xs,[Predicate("overheat","ge",85)],30)
    print("anchors:",len(s.anchors),"of",len(xs))
    print("approximate:",[round(x,1) for x in decode_numeric(s)])
    print("exact alarm:",query_mask(s,"overheat"))
    print("serialized bytes:",len(to_bytes(s)))
    print("round-trip:",query_mask(from_bytes(to_bytes(s)),"overheat")==query_mask(s,"overheat"))
if __name__=="__main__": main()
