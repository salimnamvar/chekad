# Development and first release roadmap

[Issue #4](https://github.com/salimnamvar/chekad/issues/4) sets the implementation sequence. The baseline at `a28a7c6` includes foundation, scoped timing and memory, JSON Lines, summaries and call statistics from PRs #1–#3. Each feature begins on integrated develop and advances through technical acceptance and CI.

| Milestone | Deliverable |
| --- | --- |
| `feature/duckdb-recording` | Typed, versioned DuckDB sessions and measurement batches, explicit completeness, executable readback and workload measurements |
| `feature/execution-monitoring` | Scoped monitoring across functions, coroutines, generators and async generators, with invocation and context isolation and selectable event detail |
| `feature/profiling-api` | Consistent decorators and context managers, combined timing and memory, class and descriptor support and documented attribution |
| `feature/historical-analytics` | DuckDB-backed comparisons, hotspots, percentiles and timestamp-based trends with documented query semantics |
| `feature/competitive-benchmarks` | Reproducible like-for-like comparisons and measured optimizations |

Validate recording with repeated baseline and instrumented workloads. Measure throughput, elapsed overhead, peak RSS, file size and retrieval latency, and report observed scale against the historical approximately 100 GB workload. Release requires verified product coverage, successful distribution checks and explicit owner approval.
