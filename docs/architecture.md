# Chekad target architecture

## Foundation and target

The foundation contains an inert package initializer, a typed package marker and an argparse entry point. Introduce each future layer only with its implementation and tests. The target dependency direction is:

| Layer | Responsibilities | Chekad dependencies |
| --- | --- | --- |
| domain | Immutable measurement values, identity, units, session options and validated contracts | None |
| instrumentation | Shared target binding and runtime instrumentation lifecycle where useful | domain |
| timing | Function and line intervals and hit accounting | domain, instrumentation |
| memory | Explicit memory backends and scoped samples | domain, instrumentation |
| recording | Versioned serialization and explicit output ownership | domain |
| analytics | Aggregation, hotspots, historical comparisons and trends | domain |
| visualization | Presentation of measurements and analytic summaries | domain, analytics |
| Public API and CLI | Export supported callables and compose sessions, readers and reports | Domain and relevant feature layers |

A caller constructs a session with an explicit clock and collector or sink. The engine emits measurements and keeps application values and exceptions on their original path. A recorder may serialize measurements, and analytics can consume decoded records or in-memory values. Rendering consumes analytics output. Keep plotting optional and headless by default. The foundation architecture test inspects project imports and checks for cycles. Update the allowlist before adding layers.

## Static dependency graph

The architecture test reads Python source and resolves absolute and relative import
statements. A from-import targets a local submodule when its qualified name matches
a source file. Otherwise it targets the base module or package, which preserves
dependencies on package exports. Each import also adds an edge to every intermediate
package initializer outside the importer's own package ancestry. Python loads or is
already initializing those ancestors before executing the importer, so implicit edges
back to them would create artificial cycles in sibling imports and re-exports.
Explicit dependencies on ancestor package exports still count.

The graph treats imports in functions and conditional branches as possible
dependencies. It uses source paths to identify submodules and does not evaluate
attribute bindings, runtime import order, or dynamic imports. A graph cycle marks
a structural dependency even when a particular execution could succeed.

## Measurements and limitations

- **Timing.** Store integer nanoseconds from a monotonic clock. An elapsed duration includes nested work and may include blocking and scheduling delay. Active coroutine elapsed time sums running intervals across resume and yield boundaries, including work before suspension. Wall elapsed across the full await is a separate quantity. CPU time requires a separately selected CPU clock. Define inclusive and exclusive metrics explicitly before exposing either.
- **Line events.** Count execution entries as hits. Close active intervals on the next line, yield, return or unwind. Attribute pre-yield and post-resume segments without inventing additional hits. Isolate recursion by invocation and frame, and concurrency by session ownership, task and thread as needed. Compare Python 3.13 monitoring events against scoped tracing in a prototype. Define a supported policy for existing instrumentation, initially refusing a conflicting slot with a diagnostic if coexistence is unproven. Verify cleanup on completion, failure and cancellation.
- **Memory.** Keep Python traced allocations, process RSS and reachable Python object size distinct. `tracemalloc` is process-wide and does not observe all native memory. RSS deltas include other allocations and are unsuitable as exact per-line ownership. Object snapshots need identity deduplication and an explicit scope. Record attribute deletion with a negative delta. Keep bytes in records and divide by 1,048,576 only when displaying MiB. Prototype optional object sizing before declaring an extra.
- **Recording.** DuckDB is the persistent store and versioned JSON Lines remains an interchange format. The DuckDB recorder stores one row per supplied scalar observation with session, sequence, source version, optional invocation and parent, thread and task, epoch nanoseconds, and explicit units and attribution. A session owns one process and one writer thread. The caller flushes bounded batches outside callbacks. Each transaction commits rows and progress together. Overflow returns an explicit error and marks the session incomplete on close. An open session after interruption may contain committed batches and an unknown uncommitted tail. Recording never captures argument values or source text automatically.
- **Analytics.** Use ordered timestamps when reporting slope per time and original indices when reporting slope per sample. Define underdetermined trends, duplicates, outliers and limits on robust estimation. Rank hotspots using documented timing or memory quantities. Begin with the standard library.
- **Transparency.** Expose diagnostics through the instrumentation session. During application execution, instrumentation failures must avoid masking the result, exception or cancellation. Mechanisms for callback failure containment and tracer restoration require tests before public release. Measure overhead by mode and workload. Intensive line tracing and memory sampling can materially perturb observed execution.

See the [migration inventory](legacy-migration.md) for capability-by-capability evidence and the [roadmap](roadmap.md) for implementation order.
