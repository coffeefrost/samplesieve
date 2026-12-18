# Swinging Door Trending: source-grounded variant specification

**Status:** research specification; no production implementation or strict historical-equivalence claim is approved.  
**Purpose:** identify the published variant precisely and define the mathematics and tests required before implementing a benchmark baseline.

## Source identification

The earliest detailed primary technical source located in this review is Edgar H. Bristol's U.S. Patent 4,669,097, *Data Compression for Display and Storage*. It was filed on 1985-10-21 and published on 1987-05-26. The patent describes the "Swinging Door Method", including the offset pivots, progressive upper/lower boundary slopes, crossing condition, endpoint construction, and reset procedure.

Bristol's later conference paper, *Swinging Door Trending: Adaptive Trend Recording?*, appeared in the 1990 ISA National Conference Proceedings. It is frequently cited by later SDT literature, but the 1990 paper itself has not yet been directly examined in this repository review. The 1987 patent is therefore a primary source for the variant below, not proof that every later product or paper implements identical behavior.

**Chosen reference variant for future work:** **bristol-1987-preferred-synthetic-centreline**.

This name identifies the patent's preferred endpoint calculation. A later 2019 paper by Arias Correa et al. reproduces a fixed-deviation SDT algorithm with the same broad pivot/slope/crossover construction and explicit (CD/2) endpoint formulas. That paper is a secondary technical description—not proof that every later SDT implementation is identical to Bristol's 1987 patent or 1990 ISA paper. Do not shorten the variant name to "canonical SDT" or assert compatibility with the 1990 paper, OSIsoft PI, AVEVA, or another historian.

## Geometry and state

Input points are ordered pairs:

\[
P_i=(t_i,y_i), \qquad t_i>t_{i-1}
\]

where \(t_i\) is the explicit timestamp coordinate and \(y_i\) is the value. No timestamp unit is inferred. The fixed tolerance \(E\) is finite and non-negative, expressed in the same units as \(y\).

For the first point of a corridor, \(C_0=(t_0,y_0)\), establish the two offset pivots:

\[
U=(t_0,y_0+E), \qquad L=(t_0,y_0-E).
\]

For each subsequent point \(P_i=(t_i,y_i)\), compute the candidate upper and lower door slopes:

\[
s_U(i)=\frac{y_i-(y_0+E)}{t_i-t_0},
\qquad
s_L(i)=\frac{y_i-(y_0-E)}{t_i-t_0}.
\]

Maintain the tightest corridor by retaining:

\[
S_U^{max}=\max_{j\le i}s_U(j),
\qquad
S_L^{min}=\min_{j\le i}s_L(j).
\]

The upper door only opens in the increasing-slope direction; the lower door only opens in the decreasing-slope direction. The patent's segment-end condition is reached when either current boundary crosses the opposite retained extreme:

\[
s_U(i)>S_L^{min}
\quad\text{or}\quad
s_L(i)<S_U^{max}.
\]

The inequalities above reproduce the patent's stated strict comparisons. Equality/near-equality behavior, floating-point comparison policy, and numerical tolerances must still be explicitly selected and tested; do not silently change strict comparisons to non-strict comparisons.

If no crossing occurs, retain the new point as the last in-bounds input point and continue.

If a crossing occurs, let (H) be the current out-of-bounds input point and (G) the immediately preceding input point. Emit the synthetic endpoint for the old corridor, then start the new corridor from that synthetic endpoint. **Do not drop or duplicate (H):** the 2019 Algorithm 1's NEW_WINDOW initializes the new upper/lower slopes from the still-current (H) and the new pivots; on the next input call, (H) becomes the prior point (p) and the next observation becomes (d). The paper's prose describes this as using the current point again at step 3. An implementation should preserve this exact state transition, rather than blindly appending (H) twice or forgetting it.

## Endpoint policy: two distinct variants

The patent does not require every implementation to emit an original sample as the segment endpoint. Its claims describe more than one endpoint policy. They must be benchmarked and named separately.

### Preferred synthetic-centreline endpoint

For the preferred variant selected here:

1. Let \(G\) be the last in-bounds point and \(H\) the first out-of-bounds point.
2. Identify which door was crossed.
3. Construct a boundary through the pivot of the crossed door, parallel to the opposing, unviolated door.
4. Intersect the segment \(GH\) with this constructed boundary to obtain the crossing point \(O=(t_O,y_O)\).
5. Place the synthetic corridor endpoint at \(t_O\), and offset its value \(E/2\) away from the violated boundary and toward the corridor centreline. For an upper-boundary crossing this is the downward offset; for a lower-boundary crossing it is the upward offset.
6. Emit the corridor's first point and this synthetic endpoint. Use the synthetic endpoint as the next corridor's first point, reset the retained extreme slopes, create new pivots at value offsets \(+E\) and \(-E\), and process \(H\) again in the new corridor.

The output timestamp and value may therefore be fractional and need not coincide with any original observation. The reconstructed output must retain sufficient precision to preserve the declared error property.

The 2019 Algorithm 1 gives the explicit upper-crossing construction
\[
s_o=\frac{y_H-y_G}{t_H-t_G},\qquad
t_O=\frac{u_y-y_G+s_o t_G-s_{L,\min}u_x}{s_o-s_{L,\min}},
\]
\[
c=\left(t_O,\ u_y+s_{L,\min}(t_O-u_x)-CD/2\right).
\]
For a lower crossing, it gives
\[
t_O=\frac{l_y-y_G+s_o t_G-s_{U,\max}l_x}{s_o-s_{U,\max}},
\]
\[
c=\left(t_O,\ l_y+s_{U,\max}(t_O-l_x)+CD/2\right).
\]
Here \(u\) and \(l\) are the upper and lower pivots. These are the paper's equations transcribed into \(t/y\) notation; verify them against rational-geometry test vectors before accepting an implementation.

### Previous-inbounds-sample endpoint

The patent separately allows the previous in-bounds input sample to be chosen as the endpoint. This is a different, original-sample-anchor variant. It avoids synthetic points but does not have the same endpoint geometry or potentially the same compression behavior.

Do not use this policy in a benchmark labelled **bristol-1987-preferred-synthetic-centreline**. Give it its own name and tests if implemented.

## State-machine details and reference-paper metrics

Arias Correa et al. (2019), Algorithm 1, makes the state transition concrete. It initializes the first point as both \(c\) and \(d\), initializes the extreme slopes to \(-\infty\) and \(+\infty\), and broadcasts the first corridor point. On a crossing, it broadcasts the synthetic \(c\), invokes NEW_WINDOW, resets the pivots at \(c\pm CD\), and initializes the two extreme slopes from the still-current \(d\). This is consistent with the patent's instruction to create new doors from the new corridor endpoint to the out-of-bounds point. The 2019 prose says the current point is used again in step 3; the pseudocode's state makes clear that it remains the prior point for the next observation, not a second independent copy of the same sample. The implementation must preserve that sequence.

That paper's performance metrics must not be confused with strict error guarantees or storage measurements:

- Its \(CE=\sum_i |T_i-T'_i|/\sum_i |T_i|\) is a normalized aggregate absolute reconstruction error. It is not a maximum absolute error bound.
- Its \(CR=1-\text{CompressedSamples}/\text{UncompressedSamples}\) measures sample-count reduction. It is not encoded bytes, storage cost, network bytes, or end-to-end compression ratio.
- Its combined \(CC\) is a harmonic-mean score built from \(CE\) and \(CR\). It is a paper-specific score, not a substitute for separately reporting maximum absolute error, mean/normalized error, sample reduction, and actual serialized byte counts.
- The paper reports \(O(1)\) algorithmic complexity and a 162-microsecond worst-case implementation time on a 160 MHz WeMos D1 device. Treat these as the authors' reported results for their implementation and hardware, not a transferable performance guarantee. Rebenchmark our implementation on specified hardware.

The paper's SSDT self-configuration stage is a separate adaptive-\(CD\) proposal. Keep it out of this fixed-\(CD\) baseline.

## Scope and exclusions for a fair baseline

The fixed-\(E\) corridor method is the comparison target. The patent also describes extensions such as variable error to regulate compression rate, pattern/step recognition, and other output modes. Those are not part of this baseline.

Keep these features disabled or report them as separate variants:

- adaptive or rate-dependent tolerance;
- maximum/minimum interval or forced time-based emission;
- deadband or pre-filtering;
- outlier rejection;
- step/pattern recognition or special output codes;
- preservation or separate encoding of extrema;
- post-processing or re-compression.

An implementation must define end-of-stream flush behavior explicitly. The patent's corridor mechanics do not by themselves settle every software API detail, including whether the final pending observation is emitted verbatim, represented by a synthetic endpoint, or returned through a flush result.

## Numerical and API contract required before implementation

- **Timestamps:** finite, strictly increasing, explicit numeric time coordinate; duplicates and decreasing time are rejected. Integer epoch timestamps must be differenced relative to the corridor origin before conversion to floating point, avoiding loss of small deltas caused by large absolute epoch values.
- **Values and tolerance:** finite numeric values; reject booleans, text, NaN, infinity, and overflow; \(E\ge0\).
- **Units:** timestamp scale and value/tolerance units must be declared by the caller; no hidden unit conversion.
- **Endpoint precision:** define representation for synthetic timestamps and values, serialization width, and deterministic rounding.
- **Error guarantee:** after reconstructing the emitted piecewise-linear output, compute the maximum absolute error at every original input timestamp. The candidate contract is \(|y_i-\hat y(t_i)|\le E\); it must be proven for the chosen endpoint/reset policy and tested, not inferred merely from a valid slope envelope.
- **Streaming state:** identify all per-channel retained values, slope extrema, last in-bounds point, pending out-of-bounds point, and flush state. State and buffer bounds must be explicit.
- **Numerical failure:** specify behavior for zero tolerance, equal/near-parallel lines, division by very small time deltas, extreme value magnitudes, and output-coordinate overflow.
- **No hidden heuristics:** every optional behavior is an explicit configuration and benchmark dimension.

## Verification plan

1. Hand-derived geometry vectors: constant, exact linear, monotone ramp, positive and negative steps, isolated positive/negative spikes, alternating extrema, and upper/lower door crossings.
2. Exact crossing vectors: out-of-bounds point just beyond each boundary, crossing exactly at the boundary, equality of upper/lower slope limits, and a crossing where the intersection time is fractional.
3. Irregular timestamps, large epoch-like timestamps with small exact deltas, and large timestamp gaps.
4. Verify after full reconstruction that every original point satisfies the stated maximum absolute error; test the final flush separately.
5. Deterministic randomized/property tests, with a slow rational-arithmetic oracle for small fixtures to check the optimized slope/intersection calculations.
6. Metamorphic tests: translate all timestamps, translate all values, and scale values and \(E\) by the same positive factor. A negative value scale must swap upper/lower door roles and be tested separately.
7. Adversarial numeric tests: zero/subnormal tolerance, large opposite-sign values, near-parallel boundaries, cancellation, float overflow, timestamp subtraction precision, and synthetic endpoint rounding.
8. State-machine tests: out-of-bounds point is reused by the next corridor; each input is consumed exactly once; flush is idempotent and emits pending data exactly once.
9. Compare output count, max error, CPU, memory, and complete serialized bytes against SampleSieve, the separate greedy-chord reference, and lossless baselines. Include timestamps, units, framing, and metadata consistently.

## Research sources

- E. H. Bristol, [U.S. Patent 4,669,097, *Data Compression for Display and Storage*](https://patents.google.com/patent/US4669097A/en), filed 1985-10-21, published 1987-05-26. Relevant material: description of the preferred corridor/slope process; claims 1 and 12 (boundary and segment-end logic); claims 4–9 and 15–19 (alternative endpoint representations and intersection construction); claims 20–24 (separate adaptive-rate and pattern extensions).
- E. H. Bristol, [*Swinging Door Trending: Adaptive Trend Recording?*](https://cir.nii.ac.jp/crid/1574231875546173824), ISA National Conference Proceedings (1990). Bibliographic record and cited page range vary across secondary sources; the conference paper itself remains to be directly consulted before claiming strict equivalence.
- J. Bott, [*Swinging Door Trending* (2025)](https://bott-j.github.io/2025/01/27/swinging-door-trending-part-1.html), a modern explanatory implementation and discussion of a synthetic endpoint and filter behavior.
- J. D. Arias Correa, A. S. R. Pinto, C. Montez, and E. Leão, [*Swinging Door Trending Compression Algorithm for IoT Environments* (2019), DOI 10.5753/sbesc_estendido.2019.8650](https://doi.org/10.5753/sbesc_estendido.2019.8650), especially Section II.B, Algorithm 1, and the performance-metric definitions on pp. 143–144. [Accessible paper PDF](https://pdfs.semanticscholar.org/fe00/bc1bbea2147c338898a8fa6c31a84afce467.pdf). The paper explicitly gives the synthetic endpoint equations and state transition; it separately proposes SSDT adaptive-CD training.

## Decision gate

Do not implement this as a production codec or claim canonical/historian compatibility until:

- the 1987 preferred variant and the later 1990 conference paper have been cross-checked;
- all strict comparison and endpoint choices are fixed in tests;
- a complete reconstruction/error proof is established for the chosen synthetic endpoint and reset policy;
- the rational oracle and optimized implementation agree on exhaustive small cases;
- randomized, metamorphic, numerical-adversarial, streaming, and flush tests pass; and
- comparisons include equivalent timestamp, metadata, and serialization costs.

Until then, keep the merged greedy-chord helper labelled as a greedy-chord reference only. It is not SDT.
