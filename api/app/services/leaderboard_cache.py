"""Short in-process standings cache. Not shared across instances and not HTTP-cached."""

from __future__ import annotations

import time
from typing import TypeVar

T = TypeVar("T")

LEADERBOARD_CACHE_SECONDS = 20
_expires: dict[str, tuple[float, int, list[object]]] = {}
_generation: dict[str, int] = {}


def clear_leaderboard_cache() -> None:
    _expires.clear()
    _generation.clear()


def leaderboard_generation(workspace_id: str) -> int:
    return _generation.get(workspace_id, 0)


def invalidate_leaderboard_cache(workspace_id: str) -> None:
    _generation[workspace_id] = _generation.get(workspace_id, 0) + 1
    _expires.pop(workspace_id, None)


def read_leaderboard_cache(workspace_id: str) -> list[object] | None:
    hit = _expires.get(workspace_id)
    if hit is None or hit[0] <= time.monotonic():
        _expires.pop(workspace_id, None)
        return None
    return list(hit[2])


def write_leaderboard_cache(workspace_id: str, generation: int, entries: list[T]) -> None:
    if _generation.get(workspace_id, 0) != generation:
        return
    _expires[workspace_id] = (
        time.monotonic() + LEADERBOARD_CACHE_SECONDS,
        generation,
        list(entries),
    )
