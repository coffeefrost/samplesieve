# Security Policy

## Reporting a vulnerability

Please do not publish exploitable details in a public issue. Use GitHub's private vulnerability reporting for this repository if it is enabled. If private reporting is unavailable, contact the repository owner through the contact information on their GitHub profile and include reproduction steps.

## Scope and current limitations

SampleSieve is an experimental Python reference codec. Its binary parser accepts untrusted byte input and should be treated as attack surface.

- CRC-32 is used for accidental-corruption detection, not authenticity or tamper resistance.
- The format does not provide encryption, access control, or provenance.
- No security audit or dedicated fuzzing campaign has been completed. Property-based round-trip tests and malformed-metadata regression tests are included, but they are not a substitute for sustained fuzzing or independent review.
- Do not use this prototype as a security boundary or as the sole source for safety-critical alarms.
- The parser rejects containers above 64 MiB, sample counts above 1,000,000, more than 256 predicates, more than 4,000,000 total predicate-mask cells, metadata above 1 MiB, and mask sections above the derived predicate/sample limit. The combined mask-cell limit prevents compact packed masks from expanding into excessive Python tuple memory.
- The encoder caps sample and predicate iterables before fully consuming oversized inputs.
- Validate data and enforce resource limits at the application boundary when processing untrusted inputs.

Please include the affected version, Python version, a minimal reproducer, and the expected versus actual behavior in reports.
