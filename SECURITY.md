# Security Policy

## Reporting a vulnerability

Please do not publish exploitable details in a public issue. Use GitHub's private vulnerability reporting for this repository if it is enabled. If private reporting is unavailable, contact the repository owner through the contact information on their GitHub profile and include reproduction steps.

## Scope and current limitations

SemTrace is an experimental Python reference codec. Its binary parser accepts untrusted byte input and should be treated as attack surface.

- CRC-32 is used for accidental-corruption detection, not authenticity or tamper resistance.
- The format does not provide encryption, access control, or provenance.
- No security audit or fuzzing campaign has been completed.
- Do not use this prototype as a security boundary or as the sole source for safety-critical alarms.
- Validate data and enforce resource limits at the application boundary when processing untrusted inputs.

Please include the affected version, Python version, a minimal reproducer, and the expected versus actual behavior in reports.
