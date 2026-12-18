import asyncio
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status

from app.access import catalog_phase, is_admin, is_platoon_workspace
from app.config import Settings, get_settings
from app.dependencies.auth import require_approved_user
from app.dependencies.phase import read_phase
from app.phase import Phase, with_phase
from app.dependencies.services import (
    get_assistant_service,
    get_discussion_repository,
    get_retrieval_service,
    get_source_repository,
    get_supabase_storage_client,
    get_wiki_entry_repository,
)
from app.dependencies.workspace import require_workspace
from app.models.assistant import (
    AssistantChatRequest,
    AssistantChatResponse,
    AssistantMessage,
    CreateDiscussionThreadRequest,
    DiscussionMessageResponse,
    DiscussionThreadDetailResponse,
    DiscussionThreadResponse,
    SendDiscussionMessageRequest,
    SendDiscussionMessageResponse,
    UpdateDiscussionThreadRequest,
)
from app.perf import academy_timer
from app.mathesys.study_material.images import ImageClient, ImageGenerationError
from app.models.auth import CurrentUser
from app.models.workspace import WorkspaceResponse
from app.repositories.discussions import DiscussionRepository
from app.repositories.sources import SourceRepository
from app.repositories.wiki_entries import WikiEntryRepository
from app.services.assistant import (
    AssistantService,
    elo_check_for_entry,
    resolve_discussion_submode,
    short_thread_title,
)
from app.services.discussion_scope import (
    SOURCE_DOES_NOT_COVER,
    question_fits_source,
    research_profile,
)
from app.services.discussion_sources import discussion_source_ids
from app.services.discussion_visuals import (
    DAILY_FIGURE_CAP,
    DAILY_FIGURE_CAP_MESSAGE,
    FIGURE_FAILED_MESSAGE,
    VisualAllow,
    VisualRefuse,
    discussion_figure_path,
    figure_storage_paths,
    mentions_figure,
    open_discussion_image_client,
    public_figure,
    render_discussion_figure,
    review_discussion_visual,
    stored_figure,
)
from app.services.retrieval import RetrievalService
from app.services.supabase_storage import SupabaseStorageClient, SupabaseStorageError

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/workspaces/{workspace_id}/assistant",
    tags=["assistant"],
)


@router.post("/chat", response_model=AssistantChatResponse)
async def assistant_chat(
    request: AssistantChatRequest,
    workspace: Annotated[WorkspaceResponse, Depends(require_workspace)],
    _: Annotated[CurrentUser, Depends(require_approved_user)],
    assistant: Annotated[AssistantService, Depends(get_assistant_service)],
    phase: Annotated[Phase | None, Depends(read_phase)],
) -> AssistantChatResponse:
    return await assistant.chat(request, workspace.id, phase=phase)


# --- Persisted discussion threads ------------------------------------------


def _thread_row(row: dict[str, Any]) -> dict[str, Any]:
    return {**row, "title": short_thread_title(str(row.get("title") or ""))}


def _thread_model(row: dict[str, Any]) -> DiscussionThreadResponse:
    return DiscussionThreadResponse(**_thread_row(row))


def _message_model(row: dict[str, Any], *, visual_url: str | None = None) -> DiscussionMessageResponse:
    payload = {key: value for key, value in row.items() if key != "visual"}
    return DiscussionMessageResponse(
        **payload,
        visual=public_figure(row.get("visual"), visual_url),
    )


def _figure_reviewer(assistant: AssistantService) -> Callable[..., Any]:
    def complete(*, system_prompt: str, user_prompt: str) -> Any:
        return assistant.openai_client.complete_json(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )

    return complete


def get_discussion_figure_review(
    assistant: Annotated[AssistantService, Depends(get_assistant_service)],
) -> Callable[..., Any]:
    return _figure_reviewer(assistant)


def get_discussion_scope_review(
    assistant: Annotated[AssistantService, Depends(get_assistant_service)],
) -> Callable[..., Any]:
    return _figure_reviewer(assistant)


def get_discussion_image_client() -> Callable[[], ImageClient]:
    return open_discussion_image_client


async def _message_models(
    rows: list[dict[str, Any]],
    storage: SupabaseStorageClient | None,
    settings: Settings | None,
) -> list[DiscussionMessageResponse]:
    paths = figure_storage_paths(rows)
    signed: dict[str, str] = {}
    if paths and storage is not None and settings is not None:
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
    models: list[DiscussionMessageResponse] = []
    for row in rows:
        stored = row.get("visual")
        path = str(stored.get("storage_path") or "").strip() if isinstance(stored, dict) else ""
        models.append(_message_model(row, visual_url=signed.get(path) if path else None))
    return models


async def _require_thread(
    threads: DiscussionRepository,
    thread_id: str,
    workspace_id: str,
    user_id: str,
) -> dict[str, Any]:
    thread = await threads.get_thread(thread_id, workspace_id, user_id)
    if thread is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Discussion thread not found.",
        )
    return thread


@router.get("/threads", response_model=list[DiscussionThreadResponse])
async def list_discussion_threads(
    workspace: Annotated[WorkspaceResponse, Depends(require_workspace)],
    user: Annotated[CurrentUser, Depends(require_approved_user)],
    threads: Annotated[DiscussionRepository, Depends(get_discussion_repository)],
    phase: Annotated[Phase | None, Depends(read_phase)],
) -> list[DiscussionThreadResponse]:
    rows = await threads.list_threads(workspace.id, user.id, phase=phase)
    return [_thread_model(row) for row in rows]


@router.post(
    "/threads",
    response_model=DiscussionThreadDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_discussion_thread(
    request: CreateDiscussionThreadRequest,
    workspace: Annotated[WorkspaceResponse, Depends(require_workspace)],
    user: Annotated[CurrentUser, Depends(require_approved_user)],
    threads: Annotated[DiscussionRepository, Depends(get_discussion_repository)],
    wiki_entries: Annotated[WikiEntryRepository, Depends(get_wiki_entry_repository)],
    assistant: Annotated[AssistantService, Depends(get_assistant_service)],
    phase: Annotated[Phase | None, Depends(read_phase)] = None,
    sources: Annotated[SourceRepository | None, Depends(get_source_repository)] = None,
    scope_review: Annotated[
        Callable[..., Any] | None,
        Depends(get_discussion_scope_review),
    ] = None,
) -> DiscussionThreadDetailResponse:
    title = short_thread_title(request.title)
    if not title:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Thread title is required.",
        )

    wiki_entry_id: str | None = None
    opener = request.seed_prompt.strip() if request.seed_prompt else ""
    opening = request.opening_question.strip() if request.opening_question else ""
    if request.wiki_entry_id:
        entry = await wiki_entries.get_for_workspace(request.wiki_entry_id, workspace.id)
        check = elo_check_for_entry(entry)
        if check is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Discussion starter must be a canonical ELO.",
            )
        wiki_entry_id = request.wiki_entry_id
        opener = check.question

    submode = resolve_discussion_submode(
        workspace.name,
        academics=is_admin(user),
        requested=request.submode,
    )
    all_sources = request.all_sources
    source_id = None if all_sources else request.source_id
    source_ids = await discussion_source_ids(
        sources,
        workspace_id=workspace.id,
        owner_id=workspace.owner_id,
        phase=phase,
        all_sources=all_sources,
        source_id=source_id,
    )
    row = await threads.create_thread(
        with_phase(
            {
                "workspace_id": workspace.id,
                "user_id": user.id,
                "title": title,
                "submode": submode,
                "source_id": source_id,
                "all_sources": all_sources,
                "wiki_entry_id": wiki_entry_id,
                **({"lesson_id": request.lesson_id} if request.lesson_id else {}),
            },
            phase,
        )
    )

    messages: list[DiscussionMessageResponse] = []
    if wiki_entry_id and opener:
        asked = await threads.append_message(
            {
                "thread_id": row["id"],
                "role": "user",
                "content": opener,
                "citations": [],
            }
        )
        messages.append(_message_model(asked))
        # The student asked the ELO. Answer it as a normal turn. The private
        # expected answer is only for judging a later reply, not this prompt.
        reply = await assistant.chat(
            AssistantChatRequest(
                mode="discussion",
                submode=submode,
                source_ids=source_ids,
                lesson_ids=[request.lesson_id] if request.lesson_id else None,
                messages=[AssistantMessage(role="user", content=opener)],
            ),
            workspace.id,
            phase=phase,
        )
        answered = await threads.append_message(
            {
                "thread_id": row["id"],
                "role": "assistant",
                "content": reply.answer,
                "citations": [citation.model_dump() for citation in reply.citations],
            }
        )
        messages.append(_message_model(answered))
        await threads.touch_thread(row["id"], workspace.id, user.id)
    elif opening:
        asked = await threads.append_message(
            {
                "thread_id": row["id"],
                "role": "user",
                "content": opening,
                "citations": [],
            }
        )
        messages.append(_message_model(asked))
        if all_sources:
            reply = await assistant.chat(
                AssistantChatRequest(
                    mode="discussion",
                    submode=submode,
                    source_ids=source_ids,
                    lesson_ids=[request.lesson_id] if request.lesson_id else None,
                    messages=[AssistantMessage(role="user", content=opening)],
                ),
                workspace.id,
                phase=phase,
            )
            answer = reply.answer
            citations = [citation.model_dump() for citation in reply.citations]
        else:
            source = None
            if source_id and sources is not None:
                source = await sources.get_for_workspace(
                    source_id,
                    workspace.id,
                    workspace.owner_id,
                )
            profile = research_profile(source)
            fits = False
            if profile and scope_review is not None:
                fits = await asyncio.to_thread(
                    question_fits_source,
                    opening,
                    profile,
                    scope_review,
                )
            if fits and profile:
                reply = await assistant.chat(
                    AssistantChatRequest(
                        mode="discussion",
                        submode=submode,
                        source_ids=source_ids,
                        lesson_ids=[request.lesson_id] if request.lesson_id else None,
                        messages=[AssistantMessage(role="user", content=opening)],
                    ),
                    workspace.id,
                    phase=phase,
                    source_profile=profile,
                )
                answer = reply.answer
                citations = [citation.model_dump() for citation in reply.citations]
            else:
                answer = SOURCE_DOES_NOT_COVER
                citations = []
        answered = await threads.append_message(
            {
                "thread_id": row["id"],
                "role": "assistant",
                "content": answer,
                "citations": citations,
            }
        )
        messages.append(_message_model(answered))
        await threads.touch_thread(row["id"], workspace.id, user.id)
    elif opener:
        seeded = await threads.append_message(
            {
                "thread_id": row["id"],
                "role": "assistant",
                "content": opener,
                "citations": [],
            }
        )
        messages.append(_message_model(seeded))

    return DiscussionThreadDetailResponse(**_thread_row(row), messages=messages)


@router.get("/threads/{thread_id}", response_model=DiscussionThreadDetailResponse)
async def get_discussion_thread(
    thread_id: str,
    workspace: Annotated[WorkspaceResponse, Depends(require_workspace)],
    user: Annotated[CurrentUser, Depends(require_approved_user)],
    threads: Annotated[DiscussionRepository, Depends(get_discussion_repository)],
    storage: Annotated[SupabaseStorageClient, Depends(get_supabase_storage_client)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> DiscussionThreadDetailResponse:
    with academy_timer("discussion_thread") as marks:
        thread = await _require_thread(threads, thread_id, workspace.id, user.id)
        rows = await threads.list_messages(thread_id)
        marks.set(messages=len(rows))
        return DiscussionThreadDetailResponse(
            **_thread_row(thread),
            messages=await _message_models(rows, storage, settings),
        )


@router.patch("/threads/{thread_id}", response_model=DiscussionThreadResponse)
async def update_discussion_thread(
    thread_id: str,
    request: UpdateDiscussionThreadRequest,
    workspace: Annotated[WorkspaceResponse, Depends(require_workspace)],
    user: Annotated[CurrentUser, Depends(require_approved_user)],
    threads: Annotated[DiscussionRepository, Depends(get_discussion_repository)],
) -> DiscussionThreadResponse:
    await _require_thread(threads, thread_id, workspace.id, user.id)

    payload: dict[str, Any] = {}
    if request.title is not None and short_thread_title(request.title):
        payload["title"] = short_thread_title(request.title)
    if request.submode is not None:
        if is_platoon_workspace(workspace.name):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="The Basic School discussions always use TBS.",
            )
        if not is_admin(user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Discussion style is limited to the Academics officer.",
            )
        if request.submode == "tbs":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="TBS discussions are only available in The Basic School.",
            )
        payload["submode"] = request.submode

    if not payload:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Nothing to update.",
        )

    updated = await threads.update_thread(thread_id, workspace.id, user.id, payload)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Discussion thread not found.",
        )
    return _thread_model(updated)


@router.delete("/threads/{thread_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_discussion_thread(
    thread_id: str,
    workspace: Annotated[WorkspaceResponse, Depends(require_workspace)],
    user: Annotated[CurrentUser, Depends(require_approved_user)],
    threads: Annotated[DiscussionRepository, Depends(get_discussion_repository)],
    storage: Annotated[SupabaseStorageClient, Depends(get_supabase_storage_client)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    await _require_thread(threads, thread_id, workspace.id, user.id)
    rows = await threads.list_messages(thread_id)
    paths = figure_storage_paths(rows)
    if paths:
        await storage.delete_paths(bucket=settings.sources_bucket, paths=paths)
    await threads.delete_thread(thread_id, workspace.id, user.id)


@router.post(
    "/threads/{thread_id}/messages",
    response_model=SendDiscussionMessageResponse,
)
async def send_discussion_message(
    thread_id: str,
    request: SendDiscussionMessageRequest,
    workspace: Annotated[WorkspaceResponse, Depends(require_workspace)],
    user: Annotated[CurrentUser, Depends(require_approved_user)],
    threads: Annotated[DiscussionRepository, Depends(get_discussion_repository)],
    assistant: Annotated[AssistantService, Depends(get_assistant_service)],
    wiki_entries: Annotated[WikiEntryRepository, Depends(get_wiki_entry_repository)],
    retrieval: Annotated[RetrievalService | None, Depends(get_retrieval_service)] = None,
    storage: Annotated[SupabaseStorageClient | None, Depends(get_supabase_storage_client)] = None,
    settings: Annotated[Settings | None, Depends(get_settings)] = None,
    figure_review: Annotated[
        Callable[..., Any] | None,
        Depends(get_discussion_figure_review),
    ] = None,
    image_client: Annotated[
        Callable[[], ImageClient],
        Depends(get_discussion_image_client),
    ] = open_discussion_image_client,
    sources: Annotated[SourceRepository | None, Depends(get_source_repository)] = None,
) -> SendDiscussionMessageResponse:
    content = request.content.strip()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Message content is required.",
        )

    thread = await _require_thread(threads, thread_id, workspace.id, user.id)
    phase = catalog_phase(
        workspace.name,
        thread.get("phase") if isinstance(thread.get("phase"), str) else None,
    )
    raw_source_id = thread.get("source_id")
    source_ids = await discussion_source_ids(
        sources,
        workspace_id=workspace.id,
        owner_id=workspace.owner_id,
        phase=phase,
        all_sources=thread.get("all_sources") is True,
        source_id=raw_source_id if isinstance(raw_source_id, str) else None,
    )

    history_rows = await threads.list_messages(thread_id)
    user_row = await threads.append_message(
        {
            "thread_id": thread_id,
            "role": "user",
            "content": content,
            "citations": [],
        }
    )

    async def append_assistant(
        text: str,
        citations: list[Any],
    ) -> dict[str, Any]:
        return await threads.append_message(
            {
                "thread_id": thread_id,
                "role": "assistant",
                "content": text,
                "citations": citations,
            }
        )

    async def draw_figure(decision: VisualAllow) -> dict[str, Any]:
        if storage is None or settings is None:
            raise RuntimeError("Discussion figures need storage.")
        try:
            image = await render_discussion_figure(image_client(), decision)
        except ImageGenerationError as exc:
            logger.warning("Discussion figure was not drawn: %s", exc)
            return await append_assistant(FIGURE_FAILED_MESSAGE, [])
        except Exception:
            logger.exception("Discussion figure was not drawn.")
            return await append_assistant(FIGURE_FAILED_MESSAGE, [])

        row = await append_assistant(decision.caption, list(decision.citations))
        path = discussion_figure_path(workspace.id, thread_id, str(row["id"]), image.mime_type)
        try:
            await storage.upload(
                bucket=settings.sources_bucket,
                path=path,
                content=image.data,
                content_type=image.mime_type,
            )
            updated = await threads.update_message(
                str(row["id"]),
                thread_id,
                {
                    "visual": stored_figure(
                        path=path,
                        mime_type=image.mime_type,
                        width=image.width,
                        height=image.height,
                        alt=decision.alt,
                    )
                },
            )
            if updated is None:
                raise RuntimeError("Discussion figure row was not saved.")
        except Exception:
            logger.exception("Discussion figure could not be stored.")
            try:
                await storage.delete_paths(bucket=settings.sources_bucket, paths=[path])
            except SupabaseStorageError:
                logger.warning("Discussion figure object was left in storage.", exc_info=True)
            failed = await threads.update_message(
                str(row["id"]),
                thread_id,
                {"content": FIGURE_FAILED_MESSAGE, "visual": None},
            )
            if failed is not None:
                return failed
            return {**row, "content": FIGURE_FAILED_MESSAGE, "visual": None}
        return updated

    assistant_row: dict[str, Any] | None = None
    grounded = False
    if not thread.get("wiki_entry_id") and mentions_figure(content):
        if retrieval is None:
            raise RuntimeError("Discussion figures need retrieval.")
        chunks = await retrieval.retrieve(
            content,
            workspace.id,
            source_ids=source_ids,
            lesson_ids=[thread["lesson_id"]] if thread.get("lesson_id") else None,
            phase=phase,
        )
        decision = await asyncio.to_thread(
            review_discussion_visual,
            content,
            chunks,
            figure_review or _figure_reviewer(assistant),
        )
        if isinstance(decision, VisualRefuse):
            assistant_row = await append_assistant(decision.message, [])
        elif isinstance(decision, VisualAllow):
            made = await threads.count_figures_since(
                workspace.id,
                user.id,
                since=datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0),
                limit=DAILY_FIGURE_CAP,
            )
            if made >= DAILY_FIGURE_CAP:
                assistant_row = await append_assistant(DAILY_FIGURE_CAP_MESSAGE, [])
            else:
                assistant_row = await draw_figure(decision)
                grounded = bool(isinstance(assistant_row.get("visual"), dict) and assistant_row["visual"])

    if assistant_row is None:
        chat_request = AssistantChatRequest(
            mode="discussion",
            submode=resolve_discussion_submode(
                workspace.name,
                academics=is_admin(user),
                requested=thread["submode"] if isinstance(thread.get("submode"), str) else None,
            ),
            source_ids=source_ids,
            lesson_ids=[thread["lesson_id"]] if thread.get("lesson_id") else None,
            messages=[
                AssistantMessage(role=row["role"], content=row["content"])
                for row in history_rows
            ]
            + [AssistantMessage(role="user", content=content)],
        )
        elo_check = None
        wiki_entry_id = thread.get("wiki_entry_id")
        if wiki_entry_id:
            entry = await wiki_entries.get_for_workspace(str(wiki_entry_id), workspace.id)
            elo_check = elo_check_for_entry(entry)
        response = await assistant.chat(
            chat_request,
            workspace.id,
            elo_check,
            phase=phase,
        )
        assistant_row = await append_assistant(
            response.answer,
            [citation.model_dump() for citation in response.citations],
        )
        grounded = response.grounded

    await threads.touch_thread(thread_id, workspace.id, user.id)
    signed = await _message_models([user_row, assistant_row], storage, settings)
    return SendDiscussionMessageResponse(
        user_message=signed[0],
        assistant_message=signed[1],
        grounded=grounded,
    )
