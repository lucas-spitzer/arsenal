"""Read every row of a paged PostgREST list. One page hides a large class guide."""

from collections.abc import Awaitable, Callable
from typing import Any

PAGE_SIZE = 200


async def collect_pages(
    fetch: Callable[..., Awaitable[list[Any]]],
    *,
    page_size: int = PAGE_SIZE,
) -> list[Any]:
    rows: list[Any] = []
    offset = 0
    while True:
        batch = await fetch(limit=page_size, offset=offset)
        rows.extend(batch)
        if len(batch) < page_size:
            return rows
        offset += page_size
