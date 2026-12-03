from typing import Annotated

from fastapi import Query

from app.phase import Phase, normalize_phase


def read_phase(phase: Annotated[str | None, Query()] = None) -> Phase | None:
    """Optional `phase` query. Omitted means the caller wants every phase."""
    return normalize_phase(phase)
