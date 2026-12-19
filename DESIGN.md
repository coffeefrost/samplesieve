# SampleSieve design and correctness notes

## Data model

For finite samples \(x_0,\ldots,x_{N-1}\), an encoder is given an absolute tolerance \(\varepsilon\ge 0\) and a finite set of registered predicates \(p_j\).

It stores:

- An ordered anchor set \(A=((i_0,x_{i_0}),\ldots,(i_k,x_{i_k}))\), including both endpoints when \(N>0\).
- A piecewise-linear reconstruction \(\hat{x}_i\) between adjacent anchors.
- For each registered predicate, an exact Boolean mask \(m_j[i]=p_j(x_i)\), packed one bit per sample.

The numeric and logical channels have intentionally different guarantees.

## Numeric input coercion in v1

The v1 encoder and predicate constructor use the same input policy: reject booleans, strings, bytes, and bytearrays; otherwise convert the value with Python's `float()` conversion and reject values that are not finite after conversion. Samples and predicate thresholds are therefore evaluated as binary64 values. This is a convenience conversion policy, not preservation of the source numeric type or precision; large integers and high-precision decimal values may round during conversion. The v2 design must make source numeric types and any conversion explicit.

## Numeric invariant

For every adjacent anchor pair \((a,x_a),(b,x_b)\), the encoder evaluates the linear interpolation at every original sample index \(i\in(a,b)\). It finds the sample with maximum absolute deviation. If that deviation exceeds \(\varepsilon\), that sample becomes a new anchor and the two resulting intervals are processed recursively (implemented with an explicit stack).

When the algorithm terminates, every unanchored sample in every final interval has been checked and has deviation at most \(\varepsilon\). Therefore, for the finite input samples:

\[
\max_{0\le i<N}|x_i-\hat{x}_i|\le\varepsilon.
\]

This is a sampled-data guarantee. It says nothing about unknown behavior between input samples, nor does it make the numeric channel lossless.

This bound check uses a conservative floating-point comparison: when the computed subtraction equals the requested tolerance, the implementation compares the exact integer ratios of the represented binary64 operands. If their exact difference exceeds the tolerance, the sample is retained as an anchor. Verification applies the same tie-break. This prevents a subtraction rounded down to the tolerance from being accepted as an in-bound point.

The verification report's `numeric_max_error` is a conservative binary64 comparison value, not an arbitrary-precision decimal measurement. In the rare equality-boundary case where the exact difference between represented binary64 values exceeds the tolerance but subtraction rounds to that tolerance, the implementation advances the reported value by one representable step so the bound cannot pass falsely. At the largest finite binary64 value this conservative step can be positive infinity. The separate `numeric_bound_ok` field is the pass/fail result for the requested bound.

## Exact predicate invariant

Masks are evaluated against the original finite sample sequence before the encoder returns. For each registered predicate \(p_j\):

\[
m_j[i]=p_j(x_i)\quad\text{for every }i.
\]

The mask is bit-packed for storage, but unpacking returns the same Boolean sequence. This guarantee applies only to predicates supplied during encoding; arbitrary new predicates cannot be evaluated exactly from the approximate numeric reconstruction.

## What this design does not prove

- It does not prove that the anchor set is globally minimal.
- It does not preserve timestamps, irregular sampling intervals, or provenance.
- It does not preserve unregistered event definitions or stateful logic such as hysteresis and dwell time.
- It does not guarantee a smaller file than raw storage. Noisy inputs can expand.
- CRC-32 is not cryptographic authentication.
- It does not establish novelty, patentability, or freedom to operate.

## Complexity and resource behavior

Let \(N\) be the number of samples, \(K\) the number of retained anchors, and \(P\) the number of predicates.

- Input materialization is \(O(N)\).
- Predicate evaluation and mask storage are \(O(NP)\) time and \(O(NP)\) bits, respectively (excluding Python object overhead).
- The current subdivision implementation scans the interior of each processed interval. Its worst-case running time can be \(O(N^2)\); balanced subdivision is approximately \(O(N\log N)\). It is a reference implementation, not a high-throughput streaming codec.
- The implementation currently caps samples at 1,000,000, predicates at 256, total mask cells at 4,000,000, encoder sample comparisons at 50,000,000 per call, predicate names at 1,024 characters, metadata at 1 MiB, and serialized containers at 64 MiB. The comparison budget makes worst-case subdivision fail predictably rather than consuming unbounded CPU.

## Research questions

1. Does the exact mask channel improve downstream event fidelity at a useful storage cost compared with applying event detection after conventional lossy compression?
2. How does the method compare with piecewise-linear codecs and established time-series compressors across smooth, spiky, noisy, and real telemetry datasets?
3. What is the storage/latency trade-off as tolerance, predicate count, and event rarity vary?
4. Can the encoder be redesigned for bounded-memory streaming and predictable worst-case runtime without weakening the stated invariants?

A credible evaluation should publish datasets or lawful dataset references, exact configurations, hardware/software versions, repeated timing measurements, compression ratios, maximum observed numeric error, and event precision/recall. Synthetic examples are sanity checks, not evidence of general superiority.
