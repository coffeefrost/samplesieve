# Pull-based chunk iterator

**Status:** implemented experimental helper; not a production streaming agent.

semtrace.iter_encode_chunks divides an input iterable into finite batches and
passes each batch through the existing v1 encoder. The default is 1,024 samples
per chunk. A caller may choose another positive integer up to the codec's
existing one-million-sample ceiling, subject to the existing predicate-mask
cell budget.

## What it guarantees

- Each yielded EncodedStream contains at most the configured number of samples.
- Each chunk uses the existing encoder and its sampled-point numeric error bound.
- Registered predicates remain exact within each chunk.
- Chunk output is yielded in source order, and sample indices are local to each chunk.
- The iterator does not read ahead into the next chunk until the consumer requests another result.
- Invalid input raises ChunkInputError with the already-buffered valid prefix and rejected value. The iterator stops reading immediately.
- A source failure with buffered samples raises ChunkSourceError; an encoding failure raises ChunkEncodingError. Both expose uncommitted samples in pending_samples for explicit retry, raw storage, or rejection.
- Empty input yields no chunks. An incomplete chunk is never emitted as a valid encoded result.

## What it does not guarantee

This helper bounds the input buffer by sample count, not total process RSS. Python object overhead, encoded masks, and results retained by the caller still consume memory. It does not implement timestamps, source/channel identity, a frame envelope, persistent storage, durable acknowledgement, retries, replay, restart recovery, wall-clock flushes, or a network protocol. It also does not control an upstream producer beyond normal pull-based iteration.

The consumer must only release or discard a yielded chunk according to its own durability contract. Do not treat this API as a drop-in historian, alarm, or industrial streaming agent.

## Example

```python
from semtrace import Predicate, iter_encode_chunks

for chunk in iter_encode_chunks(
    sample_source(),
    [Predicate("overheat", "ge", 85)],
    tolerance=0.25,
    max_samples=1024,
):
    persist(chunk.to_bytes())
```

The example's persist function is application code; SampleSieve does not
provide an atomic or durable sink.

## Local checks to run

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
```

The tests compare each emitted chunk with its source slice, verify numeric bounds
and exact masks, round-trip STC1 payloads, exercise one-shot predicates and
prove the iterator does not consume input ahead of demand.
