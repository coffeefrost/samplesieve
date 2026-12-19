# SampleSieve Studio (experimental)

SampleSieve Studio is an optional, local browser interface for evaluating one numeric
CSV column with the experimental v1 reference codec. It runs on your computer and
does not upload the CSV to a SampleSieve service.

## Install and launch

From a terminal in a checkout of this repository:

```bash
python -m pip install -e ".[studio]"
samplesieve-studio
```

The command starts a local Streamlit page bound to `127.0.0.1`. It should open in
your browser. Stop it with `Ctrl+C` in the terminal.

## Workflow

1. Upload a UTF-8 CSV file (maximum 64 MiB).
2. Select one numeric signal column.
3. Choose a maximum absolute numeric error tolerance in that signal's units.
4. Optionally register up to eight Boolean predicates, such as `temperature ge 85`.
5. Run the evaluation and inspect the sampled-point reconstruction and size measurements.
6. Download a row-aligned verification CSV and a JSON report.

The workbench rejects blank, malformed, and non-finite numeric values rather than
silently dropping or coercing rows. It limits input to one million rows.

## Important limitations

- This is an offline research workbench, not a production product.
- The current v1 format uses sample indices. A timestamp column is not preserved,
  interpreted, or included in the size measurements.
- Units, quality flags, irregular intervals, missing-data semantics, and channel
  identity are not modeled.
- Exact masks exist only for predicates explicitly registered before encoding.
- Nothing is guaranteed between sampled points.
- The raw float64 comparison is numeric-only; the SampleSieve container also includes
  anchors, predicate metadata, and masks. These figures are not fully like-for-like.
- No transport framing, database indexes, timestamp storage, or integration overhead
  is measured.
- Do not use this prototype for production alarms, safety functions, control loops,
  or as a historian replacement.

For a customer evaluation, obtain written permission and agree on data handling,
baselines, and success criteria before receiving any non-public telemetry.
