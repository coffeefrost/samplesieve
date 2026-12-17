# SemTrace container v1

All multi-byte fields are big-endian. Layout: header `>4sQIdII` (magic `STC1`, sample count, anchor count, absolute error tolerance, JSON metadata byte length, packed-mask byte length); then anchor records `>Qd` (sample index, float64 value); UTF-8 JSON predicate array; one MSB-first packed bit mask per predicate; and a big-endian CRC-32 over all preceding bytes.

Each mask has exactly ceil(sample_count/8) bytes. Unused low-order bits in the last byte must be zero. CRC-32 detects accidental corruption, not malicious modification. This is an experimental reference format, not a finalized interoperability standard.
