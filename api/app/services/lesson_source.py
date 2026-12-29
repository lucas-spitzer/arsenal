"""Create the catalog source that a TBS class lives on."""

from __future__ import annotations

import uuid
from typing import Any

from app.phase import with_phase
from app.repositories.sources import SourceRepository
from app.services.source_reference import ReferenceSourceError, reference_source_row


async def create_source_for_lesson(
    sources: SourceRepository,
    *,
    workspace_id: str,
    owner_id: str,
    title: str,
    phase: str | None,
) -> dict[str, Any]:
    """Insert a no-file source named for the class."""
    source_id = str(uuid.uuid4())
    taken = await sources.list_slugs_for_workspace(workspace_id)
    try:
        payload = reference_source_row(
            source_id=source_id,
            workspace_id=workspace_id,
            owner_id=owner_id,
            name=title,
            background=None,
            document_type=None,
            issuing_authority=None,
            taken_slugs=taken,
        )
    except ReferenceSourceError:
        raise
    return await sources.create(with_phase(payload, phase))
