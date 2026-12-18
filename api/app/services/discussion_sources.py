"""Which sources a discussion turn may search."""

from typing import Any

from app.repositories.sources import SourceRepository


def document_source_ids(rows: list[dict[str, Any]]) -> list[str]:
    """Document source ids. Structured data is not a discussion source."""
    ids: list[str] = []
    for row in rows:
        if row.get("source_kind") == "structured_data":
            continue
        source_id = row.get("id")
        if isinstance(source_id, str) and source_id:
            ids.append(source_id)
    return ids


async def discussion_source_ids(
    sources: SourceRepository | None,
    *,
    workspace_id: str,
    owner_id: str,
    phase: str | None,
    all_sources: bool,
    source_id: str | None,
) -> list[str] | None:
    """One source, every document in the phase and workspace, or no source filter.

    An empty list means all-sources found no documents, so segment retrieval
    matches nothing. None is a thread with no source, and leaves that filter open.
    """
    if all_sources:
        if sources is None:
            return []
        rows = await sources.list_for_workspace(workspace_id, owner_id, phase=phase)
        return document_source_ids(rows)
    if source_id:
        return [source_id]
    return None
