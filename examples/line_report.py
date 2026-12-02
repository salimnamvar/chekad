"""Profile a calculation and render a report from round-tripped line records."""

from pathlib import Path
from sys import argv

from chekad.domain import LineTiming
from chekad.recording import decode_record, encode_record
from chekad.timing import time_lines
from chekad.visualization import render_hotspots, render_hotspots_svg


def sum_squares(a_limit: int) -> int:
    """Sum squares below the limit."""
    total = 0
    for value in range(a_limit):
        total += value * value
    return total


if __name__ == "__main__":
    samples: list[LineTiming] = []
    print(f"Result: {time_lines(sum_squares, samples.append)(2000)}")
    recovered: list[LineTiming] = []
    for sample in samples:
        status, record = decode_record(encode_record(sample))
        if status == "success" and isinstance(record, LineTiming):
            recovered.append(record)
    print(render_hotspots(recovered))
    if len(argv) == 2:
        Path(argv[1]).write_text(render_hotspots_svg(recovered), encoding="utf-8")
