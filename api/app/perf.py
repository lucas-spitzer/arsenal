"""Structured timings for Academy request paths.

Log lines look like ``academy_perf surface=library ms=120 sources=40``.
``scripts/academy_baseline.py`` rolls those lines into p50 and p95.
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Iterator
from contextlib import contextmanager

logger = logging.getLogger("arsenal.perf")

_PERF_LINE = re.compile(r"academy_perf surface=(\S+) ms=(\d+(?:\.\d+)?)")


class PerfMarks:
    def __init__(self) -> None:
        self.fields: dict[str, int | float | str] = {}

    def set(self, **fields: int | float | str) -> None:
        self.fields.update(fields)


@contextmanager
def academy_timer(surface: str) -> Iterator[PerfMarks]:
    marks = PerfMarks()
    started = time.perf_counter()
    try:
        yield marks
    finally:
        elapsed_ms = round((time.perf_counter() - started) * 1000)
        extras = " ".join(f"{key}={value}" for key, value in marks.fields.items())
        logger.info("academy_perf surface=%s ms=%s %s", surface, elapsed_ms, extras)


def parse_academy_perf(text: str) -> dict[str, list[float]]:
    grouped: dict[str, list[float]] = {}
    for line in text.splitlines():
        match = _PERF_LINE.search(line)
        if match is None:
            continue
        grouped.setdefault(match.group(1), []).append(float(match.group(2)))
    return grouped


def percentile(samples: list[float], rank: float) -> float | None:
    """Linear percentile. ``rank`` is 0–1. Empty input returns None."""
    if not samples:
        return None
    ordered = sorted(samples)
    if len(ordered) == 1:
        return ordered[0]
    index = (len(ordered) - 1) * rank
    low = int(index)
    high = min(low + 1, len(ordered) - 1)
    weight = index - low
    return ordered[low] * (1 - weight) + ordered[high] * weight
