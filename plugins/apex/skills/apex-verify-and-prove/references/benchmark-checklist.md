# 7-Question Benchmark Sanity Checklist

Never report a performance speedup (`2.4x faster`, `-45% latency`, `-60% memory`) until every question below has a concrete, evidence-backed answer:

1. **Name the Limiter (Why Not Double Again?)**
   - What resource now bounds the hot path (CPU instructions, memory bandwidth, syscall/IPC RTT, disk IOPS, lock contention, network RTT)? If you cannot name why it isn't 2x faster still, you do not yet understand what you measured.
2. **Were Baseline (`A`) and Candidate (`B`) Tuned Equally?**
   - Same compiler/JIT warmup, connection pool size, batch size, cache state, dataset, and logging level? Comparing cold debug `A` against warmed `B` is invalid.
3. **Does the Arithmetic Respect Hardware & Amdahl's Law?**
   - If the touched function was 20% of total runtime, even making it instant yields at most a `1.25x` end-to-end speedup. Flag any micro-benchmark number that contradicts Amdahl's bound or physical bandwidth limits.
4. **Did Errors, Rejections, or Short-Circuits Masquerade as Fast Runs?**
   - Always assert identical **work count**, **row/byte count**, and **zero unexpected errors** between `A` and `B`. Returning `400`/`500` or empty results is very fast and completely broken.
5. **Was Noise Controlled (`>=5` Interleaved `A/B/A/B` Runs)?**
   - Thermal throttling and OS background jitter skew sequential `AAAAA` then `BBBBB` runs. Interleave `A, B, A, B, ...` for at least 5 pairs (after warmup) and report **median + `[min, max]` range**.
6. **Micro-Benchmark vs End-to-End Share?**
   - State clearly whether the delta is on an isolated micro-benchmark or a full end-to-end user request, and report both when optimizing an internal helper.
7. **Did Lazy, Buffered, or Unawaited Work Actually Complete Inside the Timer?**
   - Flush streams, `await` promises/tasks, materialize lazy iterators/query cursors, and sync GPU/disk queues *inside* the timed region so deferred work is not silently pushed past the stopwatch.
