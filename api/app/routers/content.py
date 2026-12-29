import json
from typing import Annotated, Literal
from uuid import UUID, uuid4

from app.config import get_settings
from app.dependencies.auth import require_admin
from app.dependencies.services import (
    get_supabase_rest_client,
    get_supabase_storage_client,
)
from app.dependencies.workspace import require_workspace
from app.mathesys.content import BUCKET, Brief, Phase, Review, Style, prepare
from app.models.workspace import WorkspaceResponse
from app.services.queue import get_task_queue
from app.services.supabase_rest import SupabaseRestClient
from app.services.supabase_storage import SupabaseStorageClient
from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool


def validate_path(workspace_id: UUID):
    return workspace_id


router = APIRouter(
    prefix="/workspaces/{workspace_id}/content",
    tags=["content"],
    dependencies=[Depends(require_admin), Depends(validate_path)],
)
Workspace = Annotated[WorkspaceResponse, Depends(require_workspace)]
Database = Annotated[SupabaseRestClient, Depends(get_supabase_rest_client)]
Storage = Annotated[SupabaseStorageClient, Depends(get_supabase_storage_client)]


def scope(ws, **fields):
    return {"workspace_id": f"eq.{ws.id}", **{k: f"eq.{v}" for k, v in fields.items()}}


async def profile(ws, db):
    return await db.select_one("content_profiles", filters=scope(ws)) or {
        "style": Style(brand=ws.name).model_dump(),
        "assets": {},
    }


async def project(ws, db, project_id):
    row = await db.select_one("content_projects", filters=scope(ws, id=project_id))
    if not row:
        raise HTTPException(404, "Content project not found.")
    return row


@router.get("")
async def dashboard(ws: Workspace, db: Database, phase: Phase):
    current = await profile(ws, db)
    rows = await db.select_many(
        "content_projects",
        filters=scope(ws, phase=phase),
        columns="id,title,action,created_at",
        order="created_at.desc",
    )
    return {
        "style": current["style"],
        "assets": sorted(current["assets"]),
        "projects": rows,
    }


@router.put("/style")
async def save_style(ws: Workspace, db: Database, style: Style):
    await db.request(
        "POST",
        "content_profiles",
        params={"on_conflict": "workspace_id"},
        json_body={"workspace_id": ws.id, "style": style.model_dump()},
        prefer="resolution=merge-duplicates,return=minimal",
    )
    return style


@router.get("/reference")
async def reference(ws: Workspace, db: Database, storage: Storage, key: str):
    path = (await profile(ws, db))["assets"].get(key)
    if not path or not path.startswith(f"{ws.id}/assets/"):
        raise HTTPException(404, "Unknown reference.")
    return await storage.create_signed_url(bucket=BUCKET, path=path, expires_in=600)


@router.post("")
async def create(ws: Workspace, db: Database, brief: Brief):
    config = brief.model_dump(mode="json")
    if brief.wiki_id:
        entry = await db.select_one(
            "wiki_entries",
            filters=scope(ws, id=brief.wiki_id, phase=brief.phase),
            columns="preferred_label,definition,significance,items",
        )
        if not entry:
            raise HTTPException(404, "Wiki entry not found in this phase.")
        config["excerpt"] = "\n".join(
            [
                entry["preferred_label"],
                entry["definition"],
                entry["significance"] or "",
                json.dumps(entry["items"], ensure_ascii=False),
            ]
        )
        if len(config["excerpt"]) > 16000:
            raise HTTPException(422, "Paste a shorter excerpt from this entry.")
    current = await profile(ws, db)
    assets = current["assets"]
    if brief.icon and (not brief.icon.startswith("icons/") or brief.icon not in assets):
        raise HTTPException(422, "Unknown icon.")
    config["style"] = current["style"]
    config["assets"] = {
        k: v for k, v in assets.items() if k in ("logos/logo.png", brief.icon)
    }
    return (
        await db.insert(
            "content_projects",
            {
                "workspace_id": ws.id,
                "phase": brief.phase,
                "title": brief.title,
                "config": config,
            },
        )
    )[0]


@router.get("/{project_id}")
async def detail(ws: Workspace, db: Database, project_id: UUID):
    return await project(ws, db, project_id)


@router.get("/{project_id}/file/{kind}")
async def file(
    ws: Workspace,
    db: Database,
    storage: Storage,
    project_id: UUID,
    kind: Literal["png", "mp3", "mp4"],
):
    path = (await project(ws, db, project_id))["files"].get(kind)
    if not path or not path.startswith(f"{ws.id}/{project_id}/"):
        raise HTTPException(404, "File unavailable.")
    return await storage.create_signed_url(bucket=BUCKET, path=path, expires_in=900)


@router.post("/{project_id}")
async def advance(ws: Workspace, db: Database, project_id: UUID, review: Review):
    row = await project(ws, db, project_id)
    cancel = review.action == "cancel"
    if bool(row["job"]) != cancel:
        raise HTTPException(409, "Refresh project status.")
    filters = scope(ws, id=project_id, revision=review.revision)
    job = None if cancel else str(uuid4())
    try:
        pending = None if cancel else prepare(row, review)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    rows = await db.update(
        "content_projects",
        filters=filters,
        payload={
            "revision": review.revision + 1,
            "job": job,
            "action": None if cancel else review.action,
            "pending": pending,
            "error": None,
        },
    )
    if not rows:
        raise HTTPException(409, "Project changed. Reopen it before editing.")
    if job:
        settings = get_settings()
        try:
            await run_in_threadpool(
                get_task_queue(settings).enqueue,
                "app.worker.content_runner.execute",
                str(project_id),
                job,
                job_timeout=settings.production_run_job_timeout,
            )
        except Exception as exc:
            await db.update(
                "content_projects",
                filters=scope(ws, id=project_id, job=job),
                payload={
                    "job": None,
                    "action": None,
                    "pending": None,
                    "error": "Queue unavailable.",
                },
            )
            raise HTTPException(503, "Queue unavailable. Reopen to retry.") from exc
    return rows[0]
