# Public interface

The foundation exports the import namespace `chekad`. Importing it leaves tracing, standard streams and logging configuration under the host application's control.

Run `PYTHONPATH=src scripts/environment.sh python -m chekad --help` from the repository root. The module prints help and exits successfully. Unknown options use argparse's usage error behavior and exit code 2.

The authoritative version is in `pyproject.toml`. After publication, consumers can query installed metadata through `importlib.metadata.version("chekad")`.

## Function timing

Use `chekad.timing.time_function(function, sink)` for synchronous functions and
methods, and `chekad.timing.time_async_function(function, sink)` for coroutine
functions. Apply the timing wrapper before `classmethod` or `staticmethod` when
using those descriptors. The sink receives a `chekad.domain.FunctionTiming`
sample with the qualified function name and elapsed nanoseconds on completion,
exception or cancellation. A caller can use `list.append` to retain samples.

Timing uses an inclusive monotonic elapsed interval. Async timings start when
the coroutine runs and include time suspended while awaiting. Generator
iteration and CPU time require different measurements. Clock injection supports
deterministic tests, and an optional status sink receives diagnostic messages for
ordinary clock and sample sink exceptions.

Run the example with `PYTHONPATH=src scripts/environment.sh python examples/function_timing.py`.

Use `chekad.timing.time_lines(function, sink)` for synchronous Python functions.
Each sample reports the source line, hit count and inclusive elapsed time from
line entry to the next line event or frame exit. Each recursive frame is measured independently. Recursive work also contributes to
the outer line interval. The wrapper skips measurement and optionally reports
a diagnostic when the current thread already has a tracer. Generator and
coroutine line timing are outside this API's supported scope.

## Memory

`chekad.memory.measure_allocations(function, sink)` wraps a synchronous call
inside a caller-owned `tracemalloc` session. It reports the change in current
traced Python allocation bytes, including frees. This is a process-wide
measurement and can include other threads and profiling overhead. Keep the same
tracing session active throughout each measured call.

`chekad.memory.shallow_size(objects)` returns a status and a byte total for an
explicit iterable of objects. Repeated identities count once. Referenced
children require explicit inclusion. Neither measurement represents process RSS.

## Recording

`chekad.recording.encode_record(sample)` produces one versioned JSON line.
Write it to a caller-owned text stream in invocation order and serialize access
when several callers share a stream. `decode_record(line)` returns a
message-first status and a typed sample. An interrupted line without its final
newline is reported as incomplete. Records include identifiers, measurement
units and values, with no arguments or source text.

## Analytics and reporting

`chekad.analytics.summarize_functions(records)` groups function timings by
name and returns count, minimum, maximum, total, exact mean and first-to-last
change in observation order. `rank_lines(records)` adds elapsed nanoseconds and
hits for each function and line and orders the results by time.
`chekad.visualization.render_hotspots(records)` returns a headless text report.

Run the end-to-end example with
`PYTHONPATH=src scripts/environment.sh python examples/line_report.py`.
For repeated baseline and instrumentation measurements, run
`PYTHONPATH=src scripts/environment.sh python examples/benchmark_timing.py`.

`chekad.memory.measure_line_allocations(function, sink)` uses the same
caller-owned tracing session and samples signed process-wide differences at
synchronous line boundaries. The wrapper honors the existing thread tracer
policy. Tracing and bookkeeping can materially affect these differences.

`chekad.timing.time_async_lines(function, sink)` profiles active lines in a
native coroutine. Time between a yield and resume is excluded, and segments on
the resumed line share its original hit. Results describe the coroutine's own
frame and include inline work it calls while active. Chekad reserves one of two
unassigned Python 3.13 monitoring slots for each measured invocation and
reports a skipped measurement if both slots are in use.

A nested synchronous line wrapper with its own configuration is skipped with a
diagnostic, even when it wraps the same function. The outer line still includes
time spent in that call. Recursive calls using the same wrapper keep separate
frame intervals.

If the host rejects async monitoring setup, the coroutine still runs. Cleanup
checks slot ownership before each operation and reports rejected operations.
A slot with incomplete event or callback cleanup is retained to avoid exposing
stale monitoring state to another tool. Its Chekad callbacks are inert.

## Call statistics

`chekad.timing.profile_calls(function, sink)` collects deterministic
`cProfile` call statistics for one synchronous invocation, including Python
functions and builtins. Each entry includes total and recursive call counts,
self time, and cumulative time in nanoseconds. Timing includes profiling
overhead, and Python entries include code location. The wrapper skips collection
when another profiler is active and can report that through its status sink.

Run `PYTHONPATH=src scripts/environment.sh python examples/call_statistics.py`.

`chekad.timing.profile_class(Class, sink)` instruments a plain class in place
and returns a message-first status and the original class. It wraps directly
defined synchronous instance methods, static methods, class methods and
`__init__`. Inherited or custom descriptors, other special methods, and
coroutine and generator methods are outside this API's scope. Calls nested
under an existing session contribute to that session's call statistics.

`chekad.memory.deep_size(roots)` traverses built-in dicts, lists, tuples, sets,
frozensets and deques from explicit roots. It uses shallow Python object sizes
for each unique reachable identity and terminates on cycles. Other objects are
sized as leaves. Measure stable graphs, and interpret the result as reachable
Python object bytes.

`chekad.memory.measure_attribute_changes(function, instance, sink)` compares
the reachable sizes of attributes in an explicit object's instance dictionary.
New and removed attributes have an absent side and a signed byte delta. Each
attribute measures its own reachable graph, so independent attribute sizes can
overlap. The before and after totals count shared objects once across all roots.
Slots and properties are outside this measurement.

`chekad.analytics.estimate_trend(samples, a_positions=positions)` returns
an exact Theil–Sen slope for two to 512 observations. Supply strictly increasing
timestamps for a rate per timestamp unit, or omit positions for change per
sample index. The bound limits the cost of calculating all pairwise slopes.

`chekad.visualization.render_hotspots_svg(records)` returns a standalone SVG
bar chart. It uses the same line hotspot ranking as the text report and
requires no GUI or plotting dependency. Pass an output path to
`examples/line_report.py` to save the chart from a real profiling run.

For a Python function with a code object, call statistics include the entries
reachable from its call graph root. This excludes profiler teardown functions
outside the target's execution.

Use call statistics for single-threaded workloads. Python 3.13 cProfile uses
interpreter-wide monitoring and may include activity from other threads.
If native cleanup is rejected, Chekad attempts to disable event dispatch,
retains the claimed slot when callbacks may remain, and reports the failure.
