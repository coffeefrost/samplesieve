"""Show why SampleSieve keeps numeric approximation separate from event truth.

Run with: python examples/rare_event.py
"""
from semtrace import Predicate, decode_numeric, encode, query_mask, verify

# A short over-temperature event occurs between otherwise steady samples.
samples = [50.0] * 31
samples[15] = 95.0

stream = encode(
    samples,
    predicates=[Predicate("overheat", "ge", 80.0)],
    tolerance=50.0,
)

approximation = decode_numeric(stream)
exact_alarm_history = query_mask(stream, "overheat")

print(f"Original peak: {max(samples):.1f}")
print(f"Reconstructed peak: {max(approximation):.1f}")
print(f"Alarm samples: {[i for i, active in enumerate(exact_alarm_history) if active]}")
print(f"Numeric error bound verified: {verify(stream, samples)}")

# The numeric trace is intentionally approximate. The registered alarm
# history is exact for every original sample.
assert exact_alarm_history == tuple(value >= 80.0 for value in samples)
assert max(approximation) < 80.0  # this spike is smoothed out numerically
assert verify(stream, samples)["passed"]
