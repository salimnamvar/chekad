"""Render timing hotspots as a headless text report."""

from collections.abc import Iterable

from chekad.analytics import rank_lines
from chekad.domain import LineTiming


def render_hotspots(a_records: Iterable[LineTiming]) -> str:
    """Display ranked line totals and proportional bars without a plotting backend."""
    ranked = rank_lines(a_records)
    lines = ["Elapsed (ns)  Hits  Location"]
    peak = ranked[0].elapsed_ns if ranked else 0
    bar_width = 24
    for record in ranked:
        length = (record.elapsed_ns * bar_width + peak - 1) // peak if peak else 0
        location = f"{record.function}:{record.line}"
        lines.append(f"{record.elapsed_ns:12}  {record.hits:4}  {location}  {'#' * length}".rstrip())
    return "\n".join(lines)
