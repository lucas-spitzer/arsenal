from typing import Annotated

from fastapi import Depends, Query

from app.access import catalog_phase
from app.dependencies.workspace import require_workspace
from app.models.workspace import WorkspaceResponse
from app.phase import Phase


def read_phase(
    workspace: Annotated[WorkspaceResponse, Depends(require_workspace)],
    phase: Annotated[str | None, Query()] = None,
) -> Phase | None:
    """Optional phase query. Omitted, or any workspace but The Basic School, means every phase."""
    return catalog_phase(workspace.name, phase)
