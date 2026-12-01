"""Render timing hotspots as a headless text report."""

from collections.abc import Iterable
from xml.etree.ElementTree import Element, SubElement, tostring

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


def render_hotspots_svg(a_records: Iterable[LineTiming], *, a_limit: int = 10) -> str:
    """Return a standalone SVG chart of the highest-ranked source lines.

    Args:
        a_records: Line timing records to aggregate by function and line.
        a_limit: Maximum number of chart rows. Zero produces a title-only chart.

    Returns:
        SVG text suitable for saving to a file or displaying in a browser.
    """
    ranked = rank_lines(a_records)[: max(a_limit, 0)]
    row_height = 30
    height = 68 + len(ranked) * row_height
    root = Element(
        "svg",
        {
            "xmlns": "http://www.w3.org/2000/svg",
            "viewBox": f"0 0 850 {height}",
            "role": "img",
            "aria-label": "Line hotspots by elapsed nanoseconds",
        },
    )
    SubElement(root, "rect", {"width": "850", "height": str(height), "fill": "#ffffff"})
    text_style = {"font-family": "monospace", "font-size": "13", "fill": "#14213d"}
    SubElement(
        root, "text", {**text_style, "x": "24", "y": "34", "font-size": "19"}
    ).text = "Line hotspots · elapsed ns"
    peak = ranked[0].elapsed_ns if ranked else 0
    track_width = 265
    for index, record in enumerate(ranked):
        y = 56 + index * row_height
        row = SubElement(root, "g")
        name = "".join(character if character.isprintable() else " " for character in record.function)
        label = f"{name}:{record.line}"
        display = label if len(label) <= 42 else f"…{label[-41:]}"
        SubElement(row, "title").text = f"{label} · {record.elapsed_ns} ns · {record.hits} hits"
        SubElement(row, "text", {**text_style, "x": "24", "y": str(y + 13)}).text = display
        bar = max(0, (record.elapsed_ns * track_width + peak - 1) // peak) if peak > 0 else 0
        SubElement(row, "rect", {"x": "385", "y": str(y), "width": str(bar), "height": "17", "fill": "#287271"})
        SubElement(
            row, "text", {**text_style, "x": "826", "y": str(y + 13), "text-anchor": "end"}
        ).text = f"{record.elapsed_ns:,}"
    return tostring(root, encoding="unicode")
