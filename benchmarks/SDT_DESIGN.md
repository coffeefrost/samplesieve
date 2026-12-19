# Swinging Door Trending: source-grounded variant specification

**Status:** research specification; no production implementation or strict historical-equivalence claim is approved.  
**Purpose:** distinguish the primary-source algorithm from later endpoint variants and define the numerical and streaming contract before adding a benchmark implementation.

## Source reconciliation and naming

The earliest detailed primary technical source located is Edgar H. Bristol's U.S. Patent 4,669,097, *Data Compression for Display and Storage*, filed 1985-10-21 and published 1987-05-26. It describes the Swinging Door Method: offset pivots, monotone upper/lower slope limits, a segment-end condition when the doors can no longer converge without crossing, construction of an endpoint, and reset around that endpoint.

Bristol's later conference paper, *Swinging Door Trending: Adaptive Trend Recording?*, appeared in the 1990 ISA National Conference Proceedings, pp. 749–753 (some catalogs cite pp. 749–754). Its bibliographic record is available, but the original paper at the cited author URL could not be retrieved during this review. Therefore the 1987 patent is the primary source used here; the 1990 paper is not yet independently cross-checked.

Two useful later technical descriptions are available:

- Mah, Tamhane, Tung, and Patel (1995), *Process Trending with Piecewise Linear Smoothing*, describes the SDT attributed to Bristol (1990). It says the doors open monotonically until they reach the parallel condition. It also distinguishes an unshifted/shared-endpoint mode from a separate next-interval start offset by half the maximum allowed error. This is a secondary description, not a complete source-code specification of Bristol's 1990 implementation.
- Arias Correa et al. (2019), *Swinging Door Trending Compression Algorithm for IoT Environments*, reproduces a fixed-deviation SDT pseudocode with upper/lower slope limits, explicit synthetic crossover formulas, and a new-window transition that retains the triggering input point. It cites both Bristol's 1990 paper and the 1987 patent.

**Preferred endpoint candidate under investigation (not approved as an \(E\)-bounded implementation):** **bristol-1987-preferred-crossover-half-E**.

The 1987 patent's detailed description defines each pivot as offset by \(E\), with \(E\) being one-half the corridor height. For the preferred synthetic endpoint, it calculates the crossover with the constructed boundary and then sets the new corridor endpoint to \(O_y-E/2\) for an upper crossing (or the symmetric inward offset for a lower crossing), i.e. halfway from the crossed boundary toward the corridor centreline. The patent also discusses other endpoint choices, including the corridor midpoint and last in-bounds point; claims 7–9 specify distinct endpoint representations. These are alternative choices, not the same formula.

A rational fixture below shows that the currently transcribed preferred half-\(E\) endpoint does not satisfy a strict sampled-point absolute-error bound of \(E\) under the present interpretation and state transition. This is a proof gap in our implementation specification, not a conclusion that Bristol's original method is incorrect. The original 1990 ISA paper has not yet been independently inspected, and the patent's chosen metric may be weaker or different from the strict maximum pointwise deviation we want to promise.

Do not shorten the variant name to "canonical SDT" or assert compatibility with the 1990 ISA paper, OSIsoft PI, AVEVA, or another historian.

## Unresolved endpoint geometry: implementation blocked

The current half-\(E\) transcription has a small rational counterexample. Use fixed \(E=1\) and the four original observations:

\[
A=(0,0),\quad B=(1,0),\quad C=(2,3),\quad D=(3,6).
\]

Start the corridor at \(A\), giving pivots \(U=(0,1)\) and \(L=(0,-1)\). At \(B\), the upper and lower door slopes are \(-1\) and \(1\). At \(C\), they are \(1\) and \(2\), so the tightest upper and lower slope limits both equal \(1\): the doors are parallel. \(D\) then causes an upper-door crossing.

For the documented crossover construction, the last in-bounds point is \(G=C\), the triggering point is \(H=D\), and the segment slope is \(s_o=3\). With \(S_L^{min}=1\) and \(U=(0,1)\), the current formula gives:

\[
t_O=\frac{u_y-y_G+s_o t_G-S_L^{min}u_x}{s_o-S_L^{min}}
=\frac{1-3+3\cdot2-1\cdot0}{3-1}=2,
\]

so \(O=(2,3)\). Applying the documented half-\(E\) offset gives:

\[
C_2=\left(t_O,\ u_y+S_L^{min}(t_O-u_x)-\frac{E}{2}\right)
=\left(2,\frac{5}{2}\right).
\]

The reconstructed line from \(A=(0,0)\) to \(C_2=(2,5/2)\) estimates \(5/4\) at \(t=1\), while the original \(B\) value is \(0\). The sampled-point absolute error is therefore \(5/4>E\).

Using the midpoint of the upper and lower bounds instead would put the endpoint at \((2,2)\) in this fixture, giving error exactly \(E\) at \(B\). That is a distinct endpoint construction, not a permissible silent replacement for the half-\(E\) formula.

The patent's detailed description explicitly calls \(E\) one-half the corridor height and chooses the preferred endpoint \(O_y-E/2\), toward the central trend line. It separately discusses a centreline/midpoint endpoint and a last-in-bounds endpoint, with dependent claims describing distinct endpoint choices. Those choices are not equivalent; their coexistence is not, by itself, a source contradiction. The unresolved question raised by this fixture is whether the preferred synthetic endpoint can support the strict pointwise \(\max_i |y_i-\hat y_i|\le E\) guarantee required by SampleSieve. The patent describes the endpoint as representing the trend/corridor, but the inspected text does not supply a proof of that strict metric for the reconstructed segment. The 1990 ISA paper remains unavailable for direct cross-check.

**Required before implementation:**

1. Reconcile the patent's definition of \(E\), its figures and equations, and the distinct endpoint options in claims 5–9 and 17–19; record which endpoint rule is being implemented and which error metric it actually supports.
2. Obtain and cross-check Bristol's 1990 ISA paper if possible.
3. Treat a centerline/midpoint endpoint as a separately named candidate and prove its own sampled-point bound; do not relabel it as the half-\(E\) variant.
4. Add exact-rational tests for this fixture, boundary equality, near-parallel slopes, endpoint transitions, and end-of-stream behavior.
5. Keep the existing previous-Snapshot reference separate. It models a different original-point archival state machine and does not resolve or validate the synthetic-crossover variant.

Until those steps pass independent review, the half-\(E\) candidate remains research-only and must not be used in product claims or benchmark winner comparisons.

## Fixed-deviation geometry and state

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

The upper door only opens in the increasing-slope direction; the lower door only opens in the decreasing-slope direction. The patent's out-of-bounds condition is:

\[
s_U(i)>S_L^{min}
\quad\text{or}\quad
s_L(i)<S_U^{max}.
\]

These are strict comparisons in the patent claims. Later descriptions sometimes phrase closure as reaching the parallel condition. Do not silently change the comparison to >, ≥, or an epsilon-adjusted comparison without fixing and documenting the chosen reference semantics. Exact-equality vectors must be in the test suite.

If no crossing occurs, retain the current point as the last in-bounds point and continue.

If a crossing occurs, let \(G\) be the last in-bounds point and \(H\) the current out-of-bounds point. The endpoint and next-window policies below are separate variants. The input \(H\) must neither be dropped nor submitted twice to the public API: in the 2019 pseudocode, NEW_WINDOW initializes the new window's slopes using the still-current \(H\) after moving the corridor start to the newly emitted endpoint. The next API call then advances from \(H\) to the next observation.

## Endpoint policies: do not conflate these variants

The sources describe several endpoint/continuation choices. They do not have interchangeable reconstruction, continuity, or compression behavior.

### A. Patent preferred synthetic crossover endpoint

This is the preferred endpoint candidate under investigation: bristol-1987-preferred-crossover-half-E. It is not approved for implementation as a strict error-bounded codec; the exact-rational fixture in the preceding section shows a (5E/4) sampled-point error under this transcription, so its error metric and proof must be resolved first.

1. Identify the crossed door.
2. Construct a boundary through the pivot of the crossed door, parallel to the opposing, unviolated door.
3. Intersect the segment \(GH\) with that constructed boundary to obtain \(O=(t_O,y_O)\).
4. Set the synthetic endpoint's time to \(t_O\). Shift its value half the fixed error amount from the crossed boundary toward the corridor interior.
5. Emit the old corridor start and the synthetic endpoint. Use the synthetic endpoint as the next corridor start, reset the extreme slopes, create new pivots at +E and -E, and seed the new window using \(H\).

For an upper-boundary crossing, the patent/2019 formula is:

\[
s_o=\frac{y_H-y_G}{t_H-t_G},
\qquad
t_O=\frac{u_y-y_G+s_o t_G-S_L^{min}u_x}{s_o-S_L^{min}},
\]

\[
c=\left(t_O,\ u_y+S_L^{min}(t_O-u_x)-\frac{E}{2}\right).
\]

For a lower-boundary crossing:

\[
t_O=\frac{l_y-y_G+s_o t_G-S_U^{max}l_x}{s_o-S_U^{max}},
\]

\[
c=\left(t_O,\ l_y+S_U^{max}(t_O-l_x)+\frac{E}{2}\right).
\]

Here \(u\) and \(l\) are the upper and lower pivots. These equations are transcribed from Bristol's preferred construction and the later 2019 pseudocode into \(t/y\) notation. They require independent rational-geometry test vectors, especially where \(s_o\) approaches the constructed-boundary slope. Their presence in a paper is not itself a proof that a particular floating-point implementation maintains a pointwise bound.

The endpoint time/value may be fractional and need not coincide with any original observation.

### B. Last-in-bounds shared endpoint

The 1987 patent also describes using \(G\), the last in-bounds original observation, as the corridor endpoint. It is then used as the next corridor's starting point. This avoids synthetic intersection calculation and preserves an original sample, but the patent notes that the trend direction can vary from the parallel-door direction.

This is a separate original-sample-anchor variant. It is not the preferred synthetic crossover variant.

### C. Crossing point or intermediate endpoint

The patent discusses the crossing point itself as a possible transition point and also mentions intermediate points between the crossing point and the inward-shifted preferred point. It suggests that intermediate choices can produce longer trends at the same nominal error amount. These are further endpoint variants; do not silently fold them into variant A.

### D. Half-error-offset next-interval start in the 1995 review

Mah et al. (1995), in its summary of SDT, describes the final in-interval point \(d\) as the point just before the doors become parallel. It says the next interval may start at \(d\) to avoid a vertical discontinuity, or the next interval's initial point may be offset from \(d\) by half the maximum allowed error.

This is not the same description as the patent's crossover-intersection formula. The review does not fully specify the sign/direction, exact construction, or tie-breaking of that offset. Treat it as a separately named historical variant requiring consultation of Bristol's 1990 paper before implementation.

## Deployed historian variant: FactoryTalk / PI Snapshot previous-value archival

This is a distinct operational variant and a necessary competitive baseline. It must not be assumed to emit the synthetic crossover points in variant A.

Rockwell's current FactoryTalk Historian Machine Edition help (series C, version 7-102) describes the Snapshot subsystem as follows:

1. A new Snapshot arrives.
2. The *previous* Snapshot is evaluated against the compression specification.
3. If that previous value is significant, it is sent to the event queue for archive; otherwise it is discarded.
4. The test considers all values since the last archived value against a deviation blanket extending between that last archived value and the newly arrived value.
5. The blanket is a parallelogram with total width twice the compression deviation; **CompDev** is its half-width in engineering units, while **CompDevPercent** expresses it as a percentage of span.

The Rockwell Historian Site Edition 12.01 help likewise documents the Snapshot/archive separation, linear interpolation when Step is off, the previous-Snapshot decision, and the compression attributes. Older official PI/FactoryTalk manuals describe the same previous-value archive rule. This is vendor-documented behavior—not a claim that every PI/AVEVA release, configuration, or internal implementation is byte-for-byte identical.

**Proposed reference name:** **factorytalk-pi-snapshot-previous-value**.

Observable semantics that a reproducible reference should model:

- **Input / output:** timestamped input events are received in order; on arrival of a new event, the prior Snapshot is the candidate event sent to the archive. The decision therefore has one-event lookahead/latency. It emits original observations as archive events, not patent-style synthetic crossover coordinates.
- **Deviation:** use fixed **CompDev = E** for a numeric tag, with the full deviation blanket width equal to \(2E\). The vendor glossary for FactoryTalk Historian ME describes the guarantee as every original sample lying within the configured compression deviation of the straight line between selected archive events (maximum reconstruction error no greater than **CompDev**). Preserve that claim as a documented vendor guarantee; independently test our reference implementation.
- **CompDevPercent:** treat this as a configuration conversion from point **Span** to engineering-unit deviation, not as a different geometric algorithm. Freeze the resolved engineering-unit E during a fixed-E benchmark.
- **CompMin / CompMax:** these are additional time eligibility/maximum-interval controls on archive events. They are not part of the pure geometric SDT core. For a geometry-only comparison, set **CompMin=0** and disable or make **CompMax** nonbinding. Benchmark time-filter behavior separately. Crucially, **CompMax** does not manufacture a new observation; the server waits for an externally supplied event and then applies the archive rule.
- **Bypass behavior:** the FactoryTalk ME help states compression is bypassed when compression is off, the incoming timestamp is older than the current Snapshot (out-of-order), or the point status changes. A faithful emulation must include or explicitly exclude these cases.
- **Step behavior:** the Historian SE guide states **Step=Off** uses the full swinging-door algorithm with linear interpolation. **Step=On** switches to a simpler change-versus-CompDev test rather than the full swinging-door calculation. Benchmark these as distinct data models; do not use Step=On as an SDT result.
- **Pipeline boundary:** exception reporting occurs before Snapshot/compression in some deployments. A codec benchmark over raw input samples must state whether it receives all source samples or only events admitted by exception filtering. Do not conflate ExcDev/ExcMin/ExcMax with CompDev/CompMin/CompMax.

This variant shares the high-level idea of a deviation envelope and archived-event interpolation, and its half-width parameter may be directly comparable to an absolute deviation tolerance when the vendor's stated settings apply. However, its previous-Snapshot archival state machine and bypass/timing rules differ from the patent's preferred synthetic crossover endpoint. Keep it as a separate baseline with separate tests.

Minimum independent tests for this variant:

1. A monotone straight line: only the endpoints should be archived.
2. A point just inside, exactly on, and just outside the deviation blanket.
3. A sequence in which the first out-of-envelope new Snapshot causes the *previous* Snapshot to be archived.
4. Verify that the out-of-envelope triggering Snapshot remains the current Snapshot and is not silently dropped.
5. Status change, compression disabled, and out-of-order timestamp bypasses.
6. CompMin suppresses eligible archive events only according to documented settings; CompMax accepts a new event at its time boundary but never invents a timestamp or event.
7. Step=On uses the documented non-SDT threshold behavior and is measured separately.
8. On every fixed-E data set, reconstruct the archived events with the configured interpolation model and check the maximum error at every original source timestamp against E.

**Sources:**

- Independent open-source cross-check: [gfoidl/DataCompression](https://github.com/gfoidl/DataCompression), MIT-licensed, inspected at commit `e47ae3d5bf2de70533c63aa1dd99971de1bd6340`. Its `SwingingDoorCompressionIterator` maintains lower/upper feasible slopes from the last archived point, tests the slope to an incoming point, and its iterator archives the previous Snapshot when the door closes. Its `DataPointIterator.Enumerable` implements the one-event lookahead and a final penultimate-Snapshot flush check. This is an independent implementation and behavioral cross-check, not a vendor authority or proof of exact PI internals. SampleSieve's separately written reference is `benchmarks/snapshot_previous.py`.
- Rockwell Automation, [FactoryTalk Historian Machine Edition 7-102, Compression filtering](https://www.rockwellautomation.com/en-pr/docs/factorytalk-historian-machine-edition/7-102/fthme-help-series-c-chrome-ditamap/collect-and-store-data/filter-data/compression-filtering.html), current online help. Describes the previous-Snapshot rule, bypass cases, 2E blanket width, CompDev half-width, CompMin/CompMax, and CompMax's event-filter role.
- Rockwell Automation, [FactoryTalk Historian Site Edition 12-01, Archive tag attributes](https://www.rockwellautomation.com/en-us/docs/factorytalk-historian-site-edition/12-01-00/fthistorianconfig-ditamap/about-factorytalk-historian-se/discover-new-historian-points/use-fth-discovery-rule-editor/manage-the-tag-attribute-file/create-a-tag-attribute-file/tag-attribute-file-archive.html), current online help. Describes Step=Off linear interpolation/full SDT and Step=On's simpler threshold behavior, plus compression and exception attribute separation.
- Rockwell Automation, FactoryTalk Historian Machine Edition 5-203 glossary, [official link](https://www.rockwellautomation.com/en-nz/docs/factorytalk-historian-machine-edition/5-203/fthme-help-series-b-ie-ditamap/glossary/glossary-terms.html), vendor statement of the original-sample maximum deviation guarantee.
- Rockwell Automation, PI Server Reference Guide, [official support document](https://support.rockwellautomation.com/cc/okcsFattachCustom/get/43033_14), pp. 47–48 and 93–94, older product reference with explicit CompDev/CompMin/CompMax and archive behavior.
- Rockwell Automation, [FactoryTalk Historian Machine Edition 2.1 User's Guide](https://literature.rockwellautomation.com/idc/groups/literature/documents/um/1756-um611_-en-e.pdf), pp. 106–107, earlier diagram of the deviation blanket and the archived previous value.

## What the 2019 paper's metrics do—and do not—mean

Arias Correa et al. (2019) defines:

\[
CE=\frac{\sum_i |T_i-T'_i|}{\sum_i |T_i|}
\]

and

\[
CR=1-\frac{\text{CompressedSamples}}{\text{UncompressedSamples}}.
\]

- \(CE\) is a normalized aggregate absolute reconstruction error. It is not a maximum absolute error bound. It is also undefined when the denominator is zero unless an explicit convention is added.
- \(CR\) is a reduction in sample count. It is not a byte compression ratio, storage-cost reduction, network-byte reduction, or end-to-end compression result.
- The paper's \(CC\) metric is the harmonic mean of \(CR\) and \(1-CE\). It is a paper-specific summary score, not a substitute for reporting maximum absolute error, aggregate error, sample reduction, and encoded bytes separately.
- The paper reports 192,610 temperature/humidity observations per each of two laboratory IoT devices at five-second collection intervals, and a 162-microsecond worst-case runtime on a 160 MHz WeMos D1 implementation. These are the authors' reported experiment details, not transferable performance claims for this codebase.
- The 2019 article's SSDT self-configuration stage chooses/adjusts the deviation \(CD\) using separate MEAN, EMA, ZMEAN, and RANGE approaches. Those adaptive-CD mechanisms are not part of the fixed-E baseline and must remain a separate experiment.

## Scope and exclusions for a fair baseline

The comparison target is fixed-E geometry with one endpoint policy selected in advance. The patent also describes extensions such as variable error to regulate compression rate, pattern/step recognition, and other output modes. They are not part of this baseline.

Keep these features disabled or report them as separate variants:

- adaptive or rate-dependent tolerance;
- maximum/minimum interval or forced time-based emission;
- deadband or pre-filtering;
- outlier rejection;
- step/pattern recognition or special output codes;
- preservation or separate encoding of extrema;
- post-processing or re-compression.

An implementation must define end-of-stream flush behavior explicitly. The cited descriptions do not fully settle the API behavior for the final pending observation, including whether it is emitted verbatim, represented by a synthetic endpoint, or returned through a flush result.

## Numerical and API contract required before implementation

- **Timestamps:** finite, strictly increasing, explicit numeric time coordinate; duplicates and decreasing time are rejected. Integer epoch timestamps must be differenced relative to the corridor origin before conversion to floating point, avoiding loss of small deltas caused by large absolute epoch values.
- **Values and tolerance:** finite numeric values; reject booleans, text, NaN, infinity, and overflow; \(E\ge0\).
- **Units:** timestamp scale and value/tolerance units must be declared by the caller; no hidden unit conversion.
- **Endpoint precision:** define representation for synthetic timestamps and values, serialization width, and deterministic rounding.
- **Error guarantee:** after reconstructing the emitted piecewise-linear output, compute maximum absolute error at every original input timestamp. The candidate contract is \(|y_i-\hat y(t_i)|\le E\); prove it for the selected endpoint/reset policy and test it, rather than infer it merely from a valid slope envelope.
- **Streaming state:** identify all per-channel retained values, slope extrema, last in-bounds point, pending out-of-bounds point, and flush state. State and buffer bounds must be explicit.
- **Numerical failure:** specify behavior for zero tolerance, equal/near-parallel lines, division by very small time deltas, extreme value magnitudes, and output-coordinate overflow.
- **No hidden heuristics:** every optional behavior is an explicit configuration and benchmark dimension.

## Verification plan

1. Hand-derived geometry vectors: constant, exact linear, monotone ramp, positive and negative steps, isolated positive/negative spikes, alternating extrema, and upper/lower door crossings.
2. Exact crossing vectors: out-of-bounds point just beyond each boundary, crossing exactly at the boundary, equality of upper/lower slope limits, and a crossing where the intersection time is fractional.
3. Irregular timestamps, large epoch-like timestamps with small exact deltas, and large timestamp gaps.
4. Verify after full reconstruction that every original point satisfies the stated maximum absolute error; test final flush separately.
5. Deterministic randomized/property tests, with a slow rational-arithmetic oracle for small fixtures to check optimized slope/intersection calculations.
6. Metamorphic tests: translate all timestamps, translate all values, and scale values and E by the same positive factor. A negative value scale must swap upper/lower door roles and be tested separately.
7. Adversarial numeric tests: zero/subnormal tolerance, large opposite-sign values, near-parallel boundaries, cancellation, float overflow, timestamp subtraction precision, and synthetic endpoint rounding.
8. State-machine tests: the out-of-bounds point seeds the next window exactly once; each input is consumed once; flush is idempotent and emits pending data exactly once.
9. Compare output count, maximum error, aggregate error, CPU, memory, and complete serialized bytes against SampleSieve, the separate greedy-chord reference, and lossless baselines. Include timestamps, units, framing, and metadata consistently.

## Research sources

- E. H. Bristol, [U.S. Patent 4,669,097, *Data Compression for Display and Storage*](https://patents.google.com/patent/US4669097A/en), filed 1985-10-21, published 1987-05-26. Relevant material: preferred corridor/slope process; claims 1 and 12 (boundary and segment-end logic); claims 4–9 and 15–19 (endpoint representations and intersection construction); claims 20–24 (separate adaptive-rate and pattern extensions).
- E. H. Bristol, [*Swinging Door Trending: Adaptive Trend Recording?*](https://cir.nii.ac.jp/crid/1574231875546173824), ISA National Conference Proceedings (1990), pp. 749–753 in multiple bibliographic references. The bibliographic record is available; the original proceedings paper has not yet been retrieved directly.
- R. S. H. Mah, A. C. Tamhane, S. H. Tung, and A. N. Patel, [*Process Trending with Piecewise Linear Smoothing*](https://doi.org/10.1016/0098-1354(94)E0042-L), *Computers & Chemical Engineering*, 19(2), 1995. Its "Swinging Door algorithm (Bristol, 1990)" section summarizes the parallel-door condition and distinguishes shared-endpoint and half-error-offset next-interval modes; it is a secondary review, not a substitute for the original paper.
- J. D. Arias Correa, A. S. R. Pinto, C. Montez, and E. Leão, [*Swinging Door Trending Compression Algorithm for IoT Environments*](https://doi.org/10.5753/sbesc_estendido.2019.8650), 2019, especially Section II.B, Algorithm 1, and the performance-metric definitions. [Accessible paper PDF](https://pdfs.semanticscholar.org/fe00/bc1bbea2147c338898a8fa6c31a84afce467.pdf). The paper gives explicit synthetic endpoint equations and state transition, then separately proposes SSDT adaptive-CD tuning.
- J. Bott, [*Swinging Door Trending* (2025)](https://bott-j.github.io/2025/01/27/swinging-door-trending-part-1.html), a modern explanatory implementation and discussion of a synthetic endpoint and filtering behavior.

- SampleSieve's bounded reference implementation of the previous-Snapshot variant, [snapshot_previous.py](snapshot_previous.py), has an exact-rational maximum-error verifier and a 100,000-point cap. It models only fixed-deviation geometry and end-of-stream archival; CompMin/CompMax, Step, status/out-of-order bypasses, exception filtering, and vendor-specific server behavior remain excluded.

## Decision gate

Do not implement this as a production codec or claim canonical/historian compatibility until:

- Bristol's 1990 ISA conference paper is obtained and cross-checked against the 1987 patent and the 1995 review;
- the selected endpoint and next-window policy are fixed in tests;
- a complete reconstruction/error proof is established for the chosen endpoint/reset policy;
- the rational oracle and optimized implementation agree on exhaustive small cases;
- randomized, metamorphic, numerical-adversarial, streaming, and flush tests pass; and
- comparisons include equivalent timestamp, metadata, and serialization costs.

Until then, keep the merged greedy-chord helper labelled as a greedy-chord reference only. It is not SDT.
