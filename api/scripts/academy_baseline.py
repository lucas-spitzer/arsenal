"""Summarize Academy ``academy_perf`` log lines.

Usage:
  python scripts/academy_baseline.py path/to/api.log
  python scripts/academy_baseline.py -   # stdin

Capture a Phase I session (login, Library, Reader, flashcards or quiz,
one discussion reply, Atlas me, leaderboard), then run this on the API log.
Compare p50 and p95 before and after a change. Do not ship a cut that
regresses the surface it was meant to speed up.
"""

from __future__ import annotations

import sys
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_DIR))

from app.perf import parse_academy_perf, percentile

SURFACES = (
    "library",
    "reader_segments",
    "reader_chapters",
    "reader_narration",
    "discussion_thread",
    "discussion_retrieve",
    "discussion_llm",
    "atlas_me",
    "atlas_leaderboard",
)


def summarize(text: str) -> str:
    grouped = parse_academy_perf(text)
    lines = ["surface  n  p50_ms  p95_ms"]
    for surface in SURFACES:
        samples = grouped.get(surface, [])
        p50 = percentile(samples, 0.50)
        p95 = percentile(samples, 0.95)
        p50_text = "—" if p50 is None else f"{p50:.0f}"
        p95_text = "—" if p95 is None else f"{p95:.0f}"
        lines.append(f"{surface}  {len(samples)}  {p50_text}  {p95_text}")
    extra = sorted(set(grouped) - set(SURFACES))
    for surface in extra:
        samples = grouped[surface]
        p50 = percentile(samples, 0.50)
        p95 = percentile(samples, 0.95)
        lines.append(f"{surface}  {len(samples)}  {p50:.0f}  {p95:.0f}")
    if not grouped:
        lines.append("(no academy_perf lines yet)")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python scripts/academy_baseline.py <logfile|->", file=sys.stderr)
        return 2
    source = argv[0]
    text = sys.stdin.read() if source == "-" else Path(source).read_text()
    print(summarize(text))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
