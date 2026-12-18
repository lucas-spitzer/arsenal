import asyncio
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.config import Settings, get_settings
from app.access import can_read_flashcards, can_read_library, is_admin
from app.dependencies.auth import require_admin, require_approved_user
from app.dependencies.phase import read_phase
from app.dependencies.services import (
    get_artifact_repository,
    get_assessment_repository,
    get_knowledge_project_repository,
    get_quiz_authoring_service,
    get_source_repository,
    get_supabase_storage_client,
    get_wiki_entry_repository,
    get_workspace_repository,
)
from app.dependencies.workspace import require_workspace
from app.knowledge.visuals import storage_path_of, visual_for_response
from app.models.artifact import ArtifactResponse
from app.models.assessment import (
    AssessmentVisualSignRequest,
    AssessmentVisualSignResponse,
    FlashcardResponse,
    QuizResponse,
    QuizUpdate,
    ScenarioResponse,
    SignedAssessmentVisual,
    redact_quiz_key,
    redact_scenario_key,
)
from app.models.auth import CurrentUser
from app.models.knowledge import KnowledgeRunTitle
from app.models.library import LibraryCatalogResponse
from app.models.source import SourceResponse
from app.models.wiki_entry import WikiEntryResponse, redact_elo_definitions
from app.models.workspace import WorkspaceResponse
from app.paging import collect_pages
from app.perf import academy_timer
from app.phase import Phase
from app.qngen.quiz_authoring import QuizAuthoringError, QuizAuthoringService, QuizNotFoundError
from app.repositories.artifacts import ArtifactRepository
from app.repositories.assessments import AssessmentIdError, AssessmentRepository
from app.repositories.knowledge_projects import KnowledgeProjectRepository
from app.repositories.sources import SourceRepository
from app.repositories.wiki_entries import WikiEntryRepository
from app.repositories.workspaces import WorkspaceRepository
from app.services.supabase_storage import SupabaseStorageClient

router = APIRouter(tags=["assessments"])



async def _readable_row(
    row: dict[str, Any] | None,
    user: CurrentUser,
    workspaces: WorkspaceRepository,
) -> dict[str, Any] | None:
    if not row:
        return None
    workspace = await workspaces.get(str(row["workspace_id"]))
    if not workspace or not can_read_library(
        user,
        str(workspace["owner_id"]),
        workspace_name=str(workspace.get("name") or ""),
    ):
        return None
    return row


def _visual(row: dict[str, Any]) -> dict[str, Any] | None:
    visual = row.get("visual")
    return visual if isinstance(visual, dict) else None


async def with_signed_visuals(
    rows: list[dict[str, Any]],
    storage: SupabaseStorageClient,
    settings: Settings,
) -> list[dict[str, Any]]:
    paths: list[str] = []
    seen: set[str] = set()
    for row in rows:
        path = storage_path_of(_visual(row))
        if path and path not in seen:
            seen.add(path)
            paths.append(path)

    signed: dict[str, str] = {}
    if paths:
        urls = await asyncio.gather(
            *(
                storage.create_signed_url(
                    bucket=settings.sources_bucket,
                    path=path,
                    expires_in=settings.signed_url_expires_seconds,
                )
                for path in paths
            )
        )
        signed = dict(zip(paths, urls, strict=True))

    prepared: list[dict[str, Any]] = []
    for row in rows:
        visual = _visual(row)
        path = storage_path_of(visual)
        prepared.append({**row, "visual": visual_for_response(visual, signed.get(path or ""))})
    return prepared


async def list_every_flashcard(
    assessments: AssessmentRepository,
    workspace_id: str,
    *,
    phase: str | None = None,
) -> list[dict[str, Any]]:
    """Every flashcard in the workspace. One page hides a large class guide."""
    return await collect_pages(
        lambda *, limit, offset: assessments.list_flashcards(
            workspace_id,
            phase=phase,
            limit=limit,
            offset=offset,
        )
    )


async def list_every_quiz(
    assessments: AssessmentRepository,
    workspace_id: str,
    *,
    phase: str | None = None,
) -> list[dict[str, Any]]:
    """Every quiz in the workspace. One page hides older class packs from Library."""
    return await collect_pages(
        lambda *, limit, offset: assessments.list_quizzes(
            workspace_id,
            phase=phase,
            limit=limit,
            offset=offset,
        )
    )


def with_unsigned_visuals(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep image placement on the catalog. URLs are signed when a study view opens."""
    prepared: list[dict[str, Any]] = []
    for row in rows:
        visual = _visual(row)
        prepared.append({**row, "visual": visual_for_response(visual, None)})
    return prepared


def catalog_for_reader(catalog: LibraryCatalogResponse, user: CurrentUser) -> LibraryCatalogResponse:
    """Admins keep answer keys. Students and observers get the stem and the shown options."""
    if is_admin(user):
        return catalog
    return catalog.model_copy(
        update={
            "flashcards": [],
            "quizzes": [redact_quiz_key(quiz) for quiz in catalog.quizzes],
            "scenarios": [redact_scenario_key(scenario) for scenario in catalog.scenarios],
        }
    )


def _quizzes_for(user: CurrentUser, rows: list[dict[str, Any]]) -> list[QuizResponse]:
    quizzes = [QuizResponse.model_validate(row) for row in rows]
    if is_admin(user):
        return quizzes
    return [redact_quiz_key(quiz) for quiz in quizzes]


def _scenarios_for(user: CurrentUser, rows: list[dict[str, Any]]) -> list[ScenarioResponse]:
    scenarios = [ScenarioResponse.model_validate(row) for row in rows]
    if is_admin(user):
        return scenarios
    return [redact_scenario_key(scenario) for scenario in scenarios]


async def load_library_catalog(
    *,
    workspace_id: str,
    owner_id: str,
    sources: SourceRepository,
    artifacts: ArtifactRepository,
    wiki_entries: WikiEntryRepository,
    assessments: AssessmentRepository,
    projects: KnowledgeProjectRepository,
    reveal_elo_answers: bool = True,
    phase: str | None = None,
) -> LibraryCatalogResponse:
    (
        source_rows,
        artifact_rows,
        wiki_rows,
        flashcard_rows,
        quiz_rows,
        scenario_rows,
        title_rows,
    ) = await asyncio.gather(
        sources.list_for_workspace(workspace_id, owner_id, phase=phase),
        artifacts.list_for_workspace(workspace_id, phase=phase),
        wiki_entries.list_for_workspace(workspace_id, phase=phase, limit=None),
        list_every_flashcard(assessments, workspace_id, phase=phase),
        list_every_quiz(assessments, workspace_id, phase=phase),
        assessments.list_scenarios(workspace_id, phase=phase),
        projects.list_titles(workspace_id, phase=phase),
    )
    if not reveal_elo_answers:
        wiki_rows = redact_elo_definitions(wiki_rows)
    return LibraryCatalogResponse(
        sources=[SourceResponse.model_validate(row) for row in source_rows],
        artifacts=[ArtifactResponse.model_validate(row) for row in artifact_rows],
        wiki_entries=[WikiEntryResponse.model_validate(row) for row in wiki_rows],
        flashcards=[
            FlashcardResponse.model_validate(row) for row in with_unsigned_visuals(flashcard_rows)
        ],
        quizzes=[QuizResponse.model_validate(row) for row in with_unsigned_visuals(quiz_rows)],
        scenarios=[ScenarioResponse.model_validate(row) for row in with_unsigned_visuals(scenario_rows)],
        knowledge_titles=[KnowledgeRunTitle.model_validate(row) for row in title_rows],
    )


_SIGN_CHUNK = 80


async def sign_assessment_visuals(
    *,
    workspace_id: str,
    user: CurrentUser,
    assessments: AssessmentRepository,
    storage: SupabaseStorageClient,
    settings: Settings,
    flashcard_ids: list[str],
    quiz_ids: list[str],
    scenario_ids: list[str],
) -> list[SignedAssessmentVisual]:
    """Sign visuals for rows in this workspace. Flashcards stay admin-only."""
    groups: list[tuple[str, list[str]]] = []
    if can_read_flashcards(user) and flashcard_ids:
        groups.append(("flashcards", flashcard_ids))
    if quiz_ids:
        groups.append(("quizzes", quiz_ids))
    if scenario_ids:
        groups.append(("scenarios", scenario_ids))

    rows: list[dict[str, Any]] = []
    for table, ids in groups:
        unique = list(dict.fromkeys(ids))
        for start in range(0, len(unique), _SIGN_CHUNK):
            chunk = unique[start : start + _SIGN_CHUNK]
            rows.extend(await assessments.list_visuals_by_ids(table, workspace_id, chunk))

    signed_rows = await with_signed_visuals(rows, storage, settings)
    visuals: list[SignedAssessmentVisual] = []
    for row in signed_rows:
        visual = row.get("visual")
        url = visual.get("url") if isinstance(visual, dict) else None
        if isinstance(url, str) and url:
            visuals.append(SignedAssessmentVisual(id=str(row["id"]), url=url))
    return visuals


@router.get(
    "/workspaces/{workspace_id}/library",
    response_model=LibraryCatalogResponse,
)
async def get_library(
    workspace: Annotated[WorkspaceResponse, Depends(require_workspace)],
    user: Annotated[CurrentUser, Depends(require_approved_user)],
    sources: Annotated[SourceRepository, Depends(get_source_repository)],
    artifacts: Annotated[ArtifactRepository, Depends(get_artifact_repository)],
    wiki_entries: Annotated[WikiEntryRepository, Depends(get_wiki_entry_repository)],
    assessments: Annotated[AssessmentRepository, Depends(get_assessment_repository)],
    projects: Annotated[KnowledgeProjectRepository, Depends(get_knowledge_project_repository)],
    phase: Annotated[Phase | None, Depends(read_phase)],
) -> LibraryCatalogResponse:
    with academy_timer("library") as marks:
        catalog = await load_library_catalog(
            workspace_id=workspace.id,
            owner_id=workspace.owner_id,
            sources=sources,
            artifacts=artifacts,
            wiki_entries=wiki_entries,
            assessments=assessments,
            projects=projects,
            reveal_elo_answers=is_admin(user),
            phase=phase,
        )
        catalog = catalog_for_reader(catalog, user)
        marks.set(
            sources=len(catalog.sources),
            artifacts=len(catalog.artifacts),
            wiki=len(catalog.wiki_entries),
            flashcards=len(catalog.flashcards),
            quizzes=len(catalog.quizzes),
            scenarios=len(catalog.scenarios),
        )
        return catalog


@router.post(
    "/workspaces/{workspace_id}/assessment-visuals",
    response_model=AssessmentVisualSignResponse,
)
async def sign_library_visuals(
    payload: AssessmentVisualSignRequest,
    workspace: Annotated[WorkspaceResponse, Depends(require_workspace)],
    user: Annotated[CurrentUser, Depends(require_approved_user)],
    assessments: Annotated[AssessmentRepository, Depends(get_assessment_repository)],
    storage: Annotated[SupabaseStorageClient, Depends(get_supabase_storage_client)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AssessmentVisualSignResponse:
    try:
        visuals = await sign_assessment_visuals(
            workspace_id=workspace.id,
            user=user,
            assessments=assessments,
            storage=storage,
            settings=settings,
            flashcard_ids=payload.flashcard_ids,
            quiz_ids=payload.quiz_ids,
            scenario_ids=payload.scenario_ids,
        )
    except AssessmentIdError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return AssessmentVisualSignResponse(visuals=visuals)


@router.get(
    "/workspaces/{workspace_id}/knowledge-titles",
    response_model=list[KnowledgeRunTitle],
)
async def list_knowledge_titles(
    workspace: Annotated[WorkspaceResponse, Depends(require_workspace)],
    _: Annotated[CurrentUser, Depends(require_approved_user)],
    projects: Annotated[KnowledgeProjectRepository, Depends(get_knowledge_project_repository)],
) -> list[KnowledgeRunTitle]:
    rows = await projects.list_titles(workspace.id)
    return [KnowledgeRunTitle.model_validate(row) for row in rows]


@router.get(
    "/workspaces/{workspace_id}/flashcards",
    response_model=list[FlashcardResponse],
)
async def list_flashcards(
    workspace: Annotated[WorkspaceResponse, Depends(require_workspace)],
    user: Annotated[CurrentUser, Depends(require_approved_user)],
    assessments: Annotated[AssessmentRepository, Depends(get_assessment_repository)],
    storage: Annotated[SupabaseStorageClient, Depends(get_supabase_storage_client)],
    settings: Annotated[Settings, Depends(get_settings)],
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[FlashcardResponse]:
    if not can_read_flashcards(user):
        return []
    rows = await assessments.list_flashcards(
        workspace.id,
        limit=limit,
        offset=offset,
    )
    signed = await with_signed_visuals(rows, storage, settings)
    return [FlashcardResponse.model_validate(row) for row in signed]


@router.get("/flashcards/{flashcard_id}", response_model=FlashcardResponse)
async def get_flashcard(
    flashcard_id: str,
    user: Annotated[CurrentUser, Depends(require_approved_user)],
    assessments: Annotated[AssessmentRepository, Depends(get_assessment_repository)],
    workspaces: Annotated[WorkspaceRepository, Depends(get_workspace_repository)],
    storage: Annotated[SupabaseStorageClient, Depends(get_supabase_storage_client)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> FlashcardResponse:
    row = await _readable_row(
        await assessments.get_flashcard_by_id(flashcard_id),
        user,
        workspaces,
    )

    if not row or not can_read_flashcards(user):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Flashcard not found.",
        )

    signed = await with_signed_visuals([row], storage, settings)
    return FlashcardResponse.model_validate(signed[0])


@router.get(
    "/workspaces/{workspace_id}/quizzes",
    response_model=list[QuizResponse],
)
async def list_quizzes(
    workspace: Annotated[WorkspaceResponse, Depends(require_workspace)],
    user: Annotated[CurrentUser, Depends(require_approved_user)],
    assessments: Annotated[AssessmentRepository, Depends(get_assessment_repository)],
    storage: Annotated[SupabaseStorageClient, Depends(get_supabase_storage_client)],
    settings: Annotated[Settings, Depends(get_settings)],
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[QuizResponse]:
    rows = await assessments.list_quizzes(
        workspace.id,
        limit=limit,
        offset=offset,
    )
    signed = await with_signed_visuals(rows, storage, settings)
    return _quizzes_for(user, signed)


@router.get("/quizzes/{quiz_id}", response_model=QuizResponse)
async def get_quiz(
    quiz_id: str,
    user: Annotated[CurrentUser, Depends(require_approved_user)],
    assessments: Annotated[AssessmentRepository, Depends(get_assessment_repository)],
    workspaces: Annotated[WorkspaceRepository, Depends(get_workspace_repository)],
    storage: Annotated[SupabaseStorageClient, Depends(get_supabase_storage_client)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> QuizResponse:
    row = await _readable_row(
        await assessments.get_quiz_by_id(quiz_id),
        user,
        workspaces,
    )

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quiz question not found.",
        )

    signed = await with_signed_visuals([row], storage, settings)
    return _quizzes_for(user, signed)[0]


@router.patch("/quizzes/{quiz_id}", response_model=QuizResponse)
async def update_quiz(
    quiz_id: str,
    payload: QuizUpdate,
    user: Annotated[CurrentUser, Depends(require_admin)],
    authoring: Annotated[QuizAuthoringService, Depends(get_quiz_authoring_service)],
    storage: Annotated[SupabaseStorageClient, Depends(get_supabase_storage_client)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> QuizResponse:
    try:
        row = await authoring.update_for_owner(quiz_id, user.id, payload.model_dump())
    except QuizNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except QuizAuthoringError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    signed = await with_signed_visuals([row], storage, settings)
    return QuizResponse.model_validate(signed[0])


@router.delete("/quizzes/{quiz_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_quiz(
    quiz_id: str,
    user: Annotated[CurrentUser, Depends(require_admin)],
    authoring: Annotated[QuizAuthoringService, Depends(get_quiz_authoring_service)],
) -> None:
    try:
        await authoring.delete_for_owner(quiz_id, user.id)
    except QuizNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get(
    "/workspaces/{workspace_id}/scenarios",
    response_model=list[ScenarioResponse],
)
async def list_scenarios(
    workspace: Annotated[WorkspaceResponse, Depends(require_workspace)],
    user: Annotated[CurrentUser, Depends(require_approved_user)],
    assessments: Annotated[AssessmentRepository, Depends(get_assessment_repository)],
    storage: Annotated[SupabaseStorageClient, Depends(get_supabase_storage_client)],
    settings: Annotated[Settings, Depends(get_settings)],
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ScenarioResponse]:
    rows = await assessments.list_scenarios(
        workspace.id,
        limit=limit,
        offset=offset,
    )
    signed = await with_signed_visuals(rows, storage, settings)
    return _scenarios_for(user, signed)


@router.get("/scenarios/{scenario_id}", response_model=ScenarioResponse)
async def get_scenario(
    scenario_id: str,
    user: Annotated[CurrentUser, Depends(require_approved_user)],
    assessments: Annotated[AssessmentRepository, Depends(get_assessment_repository)],
    workspaces: Annotated[WorkspaceRepository, Depends(get_workspace_repository)],
    storage: Annotated[SupabaseStorageClient, Depends(get_supabase_storage_client)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ScenarioResponse:
    row = await _readable_row(
        await assessments.get_scenario_by_id(scenario_id),
        user,
        workspaces,
    )

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scenario not found.",
        )

    signed = await with_signed_visuals([row], storage, settings)
    return _scenarios_for(user, signed)[0]
