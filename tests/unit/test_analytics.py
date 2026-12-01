"""Verify profiling summaries, hotspot sorting and headless reporting."""

from fractions import Fraction

from chekad.analytics import rank_lines, summarize_functions
from chekad.domain import FunctionTiming, LineTiming
from chekad.visualization import render_hotspots


def test_summarize_functions_preserves_order_within_each_history() -> None:
    """Compare first and last measurements in observation order."""
    summaries = summarize_functions(
        [FunctionTiming("mod.f", 9), FunctionTiming("mod.other", 1), FunctionTiming("mod.f", 4)]
    )
    first, second = summaries
    assert (first.calls, first.minimum_ns, first.maximum_ns, first.total_ns) == (2, 4, 9, 13)
    assert first.mean_ns == Fraction(13, 2)
    assert first.first_to_last_ns == -5
    assert second.first_to_last_ns == 0


def test_rank_and_render_lines() -> None:
    """Sum line hits and intervals, ordering the text report by elapsed time."""
    records = [LineTiming("mod.f", 7, 1, 4), LineTiming("mod.f", 6, 2, 9), LineTiming("mod.f", 7, 2, 10)]
    assert rank_lines(records) == (LineTiming("mod.f", 7, 3, 14), LineTiming("mod.f", 6, 2, 9))
    report = render_hotspots(records).splitlines()
    assert "Elapsed (ns)" in report[0]
    assert "mod.f:7" in report[1]
    assert "mod.f:6" in report[2]
    assert report[1].endswith("#" * 24)
