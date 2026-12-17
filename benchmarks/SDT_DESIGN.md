# Swinging Door Trending: implementation study

**Status:** research note; no implementation or compatibility claim is approved by this document.  
**Purpose:** define the algorithm variant and verification contract before adding a benchmark baseline.

## Why this needs an explicit specification

"Swinging Door Trending" (SDT) is not a sufficiently precise implementation name on its own. Published descriptions share the idea of maintaining upper and lower deviation boundaries around a trend, but differ in how they close a segment, represent its endpoint, handle time limits, and select parameters.

SampleSieve v1 stores original sample indices and values as anchors, then reconstructs by linear interpolation. A fair SDT comparison must therefore state whether it is comparing:

1. **Original-sample-anchor SDT variant:** emitted breakpoints are selected from input observations.
2. **Synthetic-centreline SDT variant:** a breakpoint may be a calculated point at a fractional timestamp/value, derived from the parallelogram boundary intersection.

These are not interchangeable. A published geometric description by Bott calculates a new output point from the intersection of a boundary and the line between the latest two input points, then offsets it to the centre of the envelope. A published IoT SDT paper likewise gives an intersection-derived point in its algorithm. Neither should be silently relabelled as an original-sample-anchor encoder.

## Geometric state

For an initial retained point (P_0=(t_0,y_0)) and absolute deviation ε, define upper and lower pivots:

- (U=(t_0,y_0+ε))
- (L=(t_0,y_0-ε))

For each subsequent observation (P_i=(t_i,y_i)), where (t_i>t_0), compute candidate slopes from the pivots:

- (s_U=(y_i-(y_0+ε))/(t_i-t_0))
- (s_L=(y_i-(y_0-ε))/(t_i-t_0))

Maintain the maximum upper slope and minimum lower slope, widening the admissible envelope as new points arrive. When the bounds diverge, the current segment cannot be extended under the selected geometry; the algorithm closes the segment and starts a new one.

This is a description of the shared envelope idea, not a complete executable specification. Exact closure-point calculation and tie-breaking must be taken from one chosen reference variant and independently verified.

## Required contract before implementation

- **Input:** finite numeric values and strictly increasing finite timestamps; no implicit timestamp-unit inference.
- **Tolerance:** finite, non-negative absolute deviation in the same unit as the channel values.
- **Output representation:** explicitly declare original-sample anchors or synthetic centreline points.
- **Reconstruction:** explicitly define interpolation domain and whether the final sample is always emitted on flush.
- **Guarantee:** measure maximum absolute deviation at every original observation after reconstruction; do not infer an error guarantee from slope-envelope state alone.
- **Streaming:** define emitted points, retained state, flush behavior, and what happens on duplicate/decreasing timestamps.
- **Resource bounds:** constant state per channel for streaming implementation; explicit handling of overflow, near-parallel lines, and extreme timestamp/value magnitudes.
- **No hidden heuristics:** maximum interval, minimum interval, deadband, adaptive tolerance, and outlier filtering are separate options and must be disabled or separately reported in the baseline.

## Verification plan

1. Hand-worked vectors: constant, exactly linear, monotone ramp, positive/negative step, isolated spike, alternating extrema, and a segment that closes exactly at the tolerance boundary.
2. Irregular timestamps, including very large epoch-like values with small deltas.
3. Deterministic randomized/property tests: for every input, reconstruct and assert maximum absolute error ≤ ε (with a documented floating-point allowance).
4. Metamorphic tests: translation in time, translation in value, and scaling both values and tolerance by the same positive factor.
5. Adversarial numerical tests: zero tolerance, subnormals, large opposite-sign values, near-parallel boundary lines, and precision loss in timestamp subtraction.
6. Compare output count and end-to-end serialized bytes against SampleSieve, the greedy-chord reference, and lossless baselines. Never compare only anchor counts.
7. Keep the baseline independent of production encoder internals; run the same verifier over all codecs.

## Research sources

- J. Bott, "Swinging Door Trending" (2025), geometric explanation, Python implementation, synthetic closure point, and flush behavior: https://bott-j.github.io/2025/01/27/swinging-door-trending-part-1.html
- J. D. Arias Correa et al., "Swinging Door Trending Compression Algorithm for IoT Environments" (2019), SDT pivot/slope procedure and intersection-derived output point: https://pdfs.semanticscholar.org/fe00/bc1bbea2147c338898a8fa6c31a84afce467.pdf
- E. H. Bristol, "Swinging door trending: adaptive trend recording?" (1990), cited as the original ISA conference work in the above literature. The original paper must be consulted before claiming strict historical equivalence.

## Decision gate

Do not call an implementation "canonical SDT" or claim a general error bound until:

- the exact variant and output representation are pinned;
- the implementation matches a published algorithm or a documented independent derivation;
- exhaustive small-state and randomized tests verify the stated reconstruction guarantee;
- numerical edge cases and irregular timestamps are covered; and
- benchmark comparisons include all framing and metadata overhead.

Until then, keep the existing greedy-chord reference labelled as such. It is a correctness baseline, not SDT.
