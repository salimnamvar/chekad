"""Verify profiling summaries, hotspot sorting and headless reporting."""

from fractions import Fraction
from xml.etree.ElementTree import fromstring

import pytest

from chekad.analytics import estimate_trend, rank_lines, summarize_functions
from chekad.domain import FunctionTiming, LineTiming
from chekad.visualization import render_hotspots, render_hotspots_svg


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


def test_robust_trend_preserves_irregular_sample_positions() -> None:
    """Recover the exact slope despite a large outlier at an irregular timestamp."""
    status, slope = estimate_trend([6, 10, 1000, 26, 46], a_positions=[0, 2, 5, 10, 20])
    assert (status, slope) == ("success", Fraction(2))
    assert estimate_trend([2, 5, 8]) == ("success", Fraction(3))


@pytest.mark.parametrize(
    ("a_samples", "a_positions", "a_diagnostic"),
    [
        ([1], None, "2 to 512"),
        ([1, 2], [0], "match"),
        ([1, 2], [7, 7], "strictly increasing"),
        ([1, 2], [8, 7], "strictly increasing"),
        (list(range(513)), None, "2 to 512"),
    ],
)
def test_robust_trend_rejects_underdetermined_or_invalid_history(
    a_samples: list[int], a_positions: list[int] | None, a_diagnostic: str
) -> None:
    """Return a diagnostic for invalid or unbounded histories."""
    status, slope = estimate_trend(a_samples, a_positions=a_positions)
    assert a_diagnostic in status
    assert slope is None


def test_svg_renders_ranked_bars_and_escapes_labels() -> None:
    """Generate parseable escaped SVG with lengths proportional to totals."""
    samples = [LineTiming("mod.<f>&g", 4, 2, 50), LineTiming("mod.h", 7, 1, 25), LineTiming("mod.x", 8, 1, 1)]
    svg = render_hotspots_svg(samples, a_limit=2)
    root = fromstring(svg)
    groups = root.findall("{*}g")
    assert len(groups) == 2
    assert groups[0].findtext("{*}title") == "mod.<f>&g:4 · 50 ns · 2 hits"
    assert [bar.attrib["width"] for bar in root.findall("{*}g/{*}rect")] == ["265", "133"]
    assert not fromstring(render_hotspots_svg([])).findall("{*}g")
