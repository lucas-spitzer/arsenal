import hashlib
import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status

from app.artifact_paths import next_available_slug, original_path, slug_from_filename
from app.config import Settings, get_settings
from app.dependencies.auth import require_admin
from app.dependencies.phase import read_phase
from app.phase import Phase, with_phase
from app.dependencies.services import (
    get_document_chapter_repository,
    get_narration_segment_repository,
    get_ndr_segment_repository,
    get_production_run_repository,
    get_source_repository,
    get_supabase_storage_client,
)
from app.dependencies.workspace import require_workspace
from app.errors import is_duplicate_key_error
from app.intellex.ingest import is_pdf_source
from app.intellex.structuring.restyle_figures import public_figure_locator
from app.perf import academy_timer
from app.models.auth import CurrentUser
from app.models.document_chapter import DocumentChapterResponse
from app.models.narration import NarrationAudioResponse, NarrationSegmentResponse
from app.models.ndr_segment import NdrSegmentResponse
from app.models.source import ReferenceSourceCreate, SourceResponse
from app.models.workspace import WorkspaceResponse
from app.repositories.document_chapters import DocumentChapterRepository
from app.repositories.narration_segments import NarrationSegmentRepository
from app.repositories.ndr_segments import NdrSegmentRepository
from app.repositories.production_runs import ProductionRunRepository
from app.repositories.sources import SourceRepository
from app.services.production_runs import ProductionRunEnqueueError, create_and_enqueue_production_run
from app.services.source_reference import (
    ReferenceSourceError,
    reference_source_row,
    upload_source_metadata,
)
from app.services.source_upload import (
    SourceUploadValidationError,
    validate_source_upload,
    validate_structured_data_upload,
)
from app.services.supabase_rest import SupabaseRestError
from app.services.supabase_storage import SupabaseStorageClient

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/workspaces/{workspace_id}/sources", tags=["sources"])


@router.get("", response_model=list[SourceResponse])
async def list_sources(
    workspace: Annotated[WorkspaceResponse, Depends(require_workspace)],
    sources: Annotated[SourceRepository, Depends(get_source_repository)],
    phase: Annotated[Phase | None, Depends(read_phase)],
) -> list[SourceResponse]:
    rows = await sources.list_for_workspace(workspace.id, workspace.owner_id, phase=phase)
    return [SourceResponse.model_validate(row) for row in rows]


@router.post("", response_model=SourceResponse, status_code=status.HTTP_201_CREATED)
async def upload_source(
    workspace: Annotated[WorkspaceResponse, Depends(require_workspace)],
    user: Annotated[CurrentUser, Depends(require_admin)],
    settings: Annotated[Settings, Depends(get_settings)],
    sources: Annotated[SourceRepository, Depends(get_source_repository)],
    production_runs: Annotated[ProductionRunRepository, Depends(get_production_run_repository)],
    storage: Annotated[SupabaseStorageClient, Depends(get_supabase_storage_client)],
    phase: Annotated[Phase | None, Depends(read_phase)],
    file: UploadFile = File(...),
    name: str | None = Form(None),
    background: str | None = Form(None),
    document_type: str | None = Form(None),
    issuing_authority: str | None = Form(None),
) -> SourceResponse:
    content = await file.read()

    try:
        safe_filename, mime_type = validate_source_upload(
            filename=file.filename,
            content_type=file.content_type,
            content=content,
        )
        metadata = upload_source_metadata(
            name=name,
            background=background,
            document_type=document_type,
            issuing_authority=issuing_authority,
        )
    except (SourceUploadValidationError, ReferenceSourceError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    row = await _store_source(
        workspace=workspace,
        user=user,
        settings=settings,
        sources=sources,
        storage=storage,
        filename=safe_filename,
        mime_type=mime_type,
        content=content,
        source_kind="document",
        source_status="stored",
        phase=phase,
        source_metadata=metadata or None,
    )
    source_id = str(row["id"])

    if is_pdf_source(mime_type, safe_filename):
        try:
            await create_and_enqueue_production_run(
                workspace_id=workspace.id,
                owner_id=user.id,
                source_ids=[source_id],
                target_artifacts=[],
                settings=settings,
                production_runs=production_runs,
                phase=phase,
            )
        except ProductionRunEnqueueError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Source uploaded but ingest could not be queued. Is Redis running?",
            ) from exc

    return SourceResponse.model_validate(row)


@router.post(
    "/structured-data",
    response_model=SourceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_structured_data_source(
    workspace: Annotated[WorkspaceResponse, Depends(require_workspace)],
    user: Annotated[CurrentUser, Depends(require_admin)],
    settings: Annotated[Settings, Depends(get_settings)],
    sources: Annotated[SourceRepository, Depends(get_source_repository)],
    storage: Annotated[SupabaseStorageClient, Depends(get_supabase_storage_client)],
    phase: Annotated[Phase | None, Depends(read_phase)],
    file: UploadFile = File(...),
) -> SourceResponse:
    """Store a JSON notes file as-is. No ingest run and no other stages."""
    content = await file.read()

    try:
        safe_filename, mime_type = validate_structured_data_upload(
            filename=file.filename,
            content=content,
        )
    except SourceUploadValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    row = await _store_source(
        workspace=workspace,
        user=user,
        settings=settings,
        sources=sources,
        storage=storage,
        filename=safe_filename,
        mime_type=mime_type,
        content=content,
        source_kind="structured_data",
        source_status="ready",
        phase=phase,
    )
    return SourceResponse.model_validate(row)


@router.post(
    "/reference",
    response_model=SourceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_reference_source(
    payload: ReferenceSourceCreate,
    workspace: Annotated[WorkspaceResponse, Depends(require_workspace)],
    user: Annotated[CurrentUser, Depends(require_admin)],
    sources: Annotated[SourceRepository, Depends(get_source_repository)],
    phase: Annotated[Phase | None, Depends(read_phase)],
) -> SourceResponse:
    """Insert a source that can be referenced before its file is uploaded."""
    source_id = str(uuid.uuid4())
    taken = await sources.list_slugs_for_workspace(workspace.id)
    try:
        row_payload = reference_source_row(
            source_id=source_id,
            workspace_id=workspace.id,
            owner_id=user.id,
            name=payload.name,
            background=payload.background,
            document_type=payload.document_type,
            issuing_authority=payload.issuing_authority,
            taken_slugs=taken,
        )
    except ReferenceSourceError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    try:
        row = await sources.create(with_phase(row_payload, phase))
    except SupabaseRestError as exc:
        if is_duplicate_key_error(exc):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Could not create that source. Try a different name.",
            ) from exc
        raise

    return SourceResponse.model_validate(row)


async def _store_source(
    *,
    workspace: WorkspaceResponse,
    user: CurrentUser,
    settings: Settings,
    sources: SourceRepository,
    storage: SupabaseStorageClient,
    filename: str,
    mime_type: str,
    content: bytes,
    source_kind: str,
    source_status: str,
    phase: str | None = None,
    source_metadata: dict[str, str] | None = None,
) -> dict:
    """Upload the original file and insert its ``sources`` row."""
    file_hash = hashlib.sha256(content).hexdigest()
    taken = await sources.list_slugs_for_workspace(workspace.id)
    slug = next_available_slug(slug_from_filename(filename), taken)
    storage_path = original_path(workspace.slug, slug, filename)

    await storage.upload(
        bucket=settings.sources_bucket,
        path=storage_path,
        content=content,
        content_type=mime_type,
        upsert=False,
    )

    try:
        return await sources.create(
            with_phase(
                {
                    "id": str(uuid.uuid4()),
                    "workspace_id": workspace.id,
                    "owner_id": user.id,
                    "filename": filename,
                    "slug": slug,
                    "mime_type": mime_type,
                    "storage_path": storage_path,
                    "file_hash": file_hash,
                    "file_size_bytes": len(content),
                    "status": source_status,
                    "source_kind": source_kind,
                    **({"source_metadata": source_metadata} if source_metadata else {}),
                },
                phase,
            ),
        )
    except SupabaseRestError as exc:
        try:
            await storage.delete(
                bucket=settings.sources_bucket,
                path=storage_path,
            )
        except Exception:
            logger.exception(
                "Failed to delete orphaned source upload at %s after DB error",
                storage_path,
            )

        if is_duplicate_key_error(exc):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This file has already been uploaded to the workspace.",
            ) from exc

        raise


@router.get("/{source_id}", response_model=SourceResponse)
async def get_source(
    source_id: str,
    workspace: Annotated[WorkspaceResponse, Depends(require_workspace)],
    sources: Annotated[SourceRepository, Depends(get_source_repository)],
) -> SourceResponse:
    row = await sources.get_for_workspace(source_id, workspace.id, workspace.owner_id)

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Source not found.",
        )

    return SourceResponse.model_validate(row)


@router.get("/{source_id}/segments", response_model=list[NdrSegmentResponse])
async def list_source_segments(
    source_id: str,
    workspace: Annotated[WorkspaceResponse, Depends(require_workspace)],
    segments: Annotated[NdrSegmentRepository, Depends(get_ndr_segment_repository)],
    storage: Annotated[SupabaseStorageClient, Depends(get_supabase_storage_client)],
    settings: Annotated[Settings, Depends(get_settings)],
    limit: Annotated[int, Query(ge=1, le=1000)] = 500,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[NdrSegmentResponse]:
    with academy_timer("reader_segments") as marks:
        try:
            rows = await segments.list_for_source(
                source_id,
                workspace.id,
                workspace.owner_id,
                limit=limit,
                offset=offset,
            )
        except LookupError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Source not found.",
            ) from exc
        marks.set(rows=len(rows), offset=offset)
        return [await _segment_response(row, storage, settings) for row in rows]


async def _segment_response(
    row: dict,
    storage: SupabaseStorageClient,
    settings: Settings,
) -> NdrSegmentResponse:
    if row.get("kind") != "figure":
        return NdrSegmentResponse.model_validate(row)
    locator = row.get("locator") if isinstance(row.get("locator"), dict) else {}
    path = locator.get("path")
    url = None
    if isinstance(path, str) and path:
        try:
            url = await storage.create_signed_url(
                bucket=settings.sources_bucket,
                path=path,
                expires_in=settings.signed_url_expires_seconds,
            )
        except Exception:
            logger.exception("Could not sign figure %s", path)
    return NdrSegmentResponse.model_validate(
        {**row, "locator": public_figure_locator(locator, url)}
    )


@router.get("/{source_id}/chapters", response_model=list[DocumentChapterResponse])
async def list_source_chapters(
    source_id: str,
    workspace: Annotated[WorkspaceResponse, Depends(require_workspace)],
    chapters: Annotated[DocumentChapterRepository, Depends(get_document_chapter_repository)],
    limit: Annotated[int, Query(ge=1, le=1000)] = 500,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[DocumentChapterResponse]:
    with academy_timer("reader_chapters") as marks:
        try:
            rows = await chapters.list_for_source(
                source_id,
                workspace.id,
                workspace.owner_id,
                limit=limit,
                offset=offset,
            )
        except LookupError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Source not found.",
            ) from exc
        marks.set(rows=len(rows))
        return [DocumentChapterResponse.model_validate(row) for row in rows]


@router.get("/{source_id}/narration", response_model=list[NarrationSegmentResponse])
async def list_source_narration(
    source_id: str,
    workspace: Annotated[WorkspaceResponse, Depends(require_workspace)],
    narration: Annotated[NarrationSegmentRepository, Depends(get_narration_segment_repository)],
    model_id: Annotated[str | None, Query()] = None,
    voice_id: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=2000)] = 1000,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[NarrationSegmentResponse]:
    with academy_timer("reader_narration") as marks:
        try:
            rows = await narration.list_for_source(
                source_id,
                workspace.id,
                workspace.owner_id,
                model_id=model_id,
                voice_id=voice_id,
                limit=limit,
                offset=offset,
            )
        except LookupError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Source not found.",
            ) from exc
        marks.set(rows=len(rows), offset=offset)
        return [NarrationSegmentResponse.model_validate(row) for row in rows]


@router.get(
    "/{source_id}/narration/{narration_id}/audio",
    response_model=NarrationAudioResponse,
)
async def get_source_narration_audio(
    source_id: str,
    narration_id: str,
    workspace: Annotated[WorkspaceResponse, Depends(require_workspace)],
    narration: Annotated[NarrationSegmentRepository, Depends(get_narration_segment_repository)],
    storage: Annotated[SupabaseStorageClient, Depends(get_supabase_storage_client)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> NarrationAudioResponse:
    try:
        row = await narration.get_by_id(source_id, narration_id, workspace.id, workspace.owner_id)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Source not found.",
        ) from exc

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Narration not found for this segment.",
        )

    audio_url = await storage.create_signed_url(
        bucket=settings.sources_bucket,
        path=row["audio_path"],
        expires_in=settings.signed_url_expires_seconds,
    )

    return NarrationAudioResponse(
        narration_id=narration_id,
        segment_id=row["segment_id"],
        audio_url=audio_url,
        expires_in=settings.signed_url_expires_seconds,
    )


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_source(
    source_id: str,
    workspace: Annotated[WorkspaceResponse, Depends(require_workspace)],
    user: Annotated[CurrentUser, Depends(require_admin)],
    settings: Annotated[Settings, Depends(get_settings)],
    sources: Annotated[SourceRepository, Depends(get_source_repository)],
    storage: Annotated[SupabaseStorageClient, Depends(get_supabase_storage_client)],
) -> None:
    try:
        row = await sources.delete(source_id, workspace.id, user.id)
    except SupabaseRestError as exc:
        if "foreign key" in str(exc).lower():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This source still has a knowledge project. Remove that project first.",
            ) from exc
        raise

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Source not found.",
        )

    storage_path = str(row.get("storage_path") or "").strip()
    if not storage_path or storage_path == "pending":
        return

    await storage.delete_paths(
        bucket=settings.sources_bucket,
        paths=[storage_path],
    )
