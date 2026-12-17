# Security Policy

## Reporting a vulnerability

Please do not publish exploitable details in a public issue. Use GitHub's private vulnerability reporting for this repository if it is enabled. If private reporting is unavailable, contact the repository owner through the contact information on their GitHub profile and include reproduction steps.

## Scope and current limitations

SampleSieve is an experimental Python reference codec. The current package support range is Python 3.11–3.15; Python 3.10 is end-of-life and is no longer in the supported CI matrix. Its binary parser accepts untrusted byte input and should be treated as attack surface.

- CRC-32 is used for accidental-corruption detection, not authenticity or tamper resistance.
- The format does not provide encryption, access control, or provenance.
- No independent security audit or sustained fuzzing campaign has been completed. Automated CodeQL analysis is configured, but a clean scan is not a security audit or a guarantee of absence of vulnerabilities. CI now runs a short 10,000-iteration Atheris parser-fuzz smoke test, alongside property-based round-trip tests and malformed-metadata regression tests; these are not substitutes for a sustained campaign or independent review.
- Do not use this prototype as a security boundary or as the sole source for safety-critical alarms.
- The parser rejects containers above 64 MiB, sample counts above 1,000,000, more than 256 predicates, more than 4,000,000 total predicate-mask cells, metadata above 1 MiB, and mask sections above the derived predicate/sample limit. The combined mask-cell limit prevents compact packed masks from expanding into excessive Python tuple memory. For `memoryview` inputs, the byte limit is checked with `nbytes` before copying the buffer.
- The encoder caps sample and predicate iterables before fully consuming oversized inputs and stops after 50,000,000 sample comparisons per call.
- Validate data and enforce resource limits at the application boundary when processing untrusted inputs.

To run the parser fuzz smoke test locally, install `.[fuzz]` and run `python fuzz/fuzz_from_bytes.py -runs=10000`. Please include the affected version, Python version, a minimal reproducer, and the expected versus actual behavior in reports.
