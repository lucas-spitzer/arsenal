import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.config import get_settings
from app.dependencies.auth import require_approved_user
from app.errors import register_exception_handlers
from app.services.http_client import close_shared_client
from app.logging_config import configure_logging
from app.models.auth import CurrentUser, CurrentUserResponse
from app.routers import (
    assistant,
    artifacts,
    assessments,
    atlas,
    calendar,
    content,
    email_code,
    image,
    llm,
    production_runs,
    quiz_results,
    reader,
    stages,
    sources,
    knowledge,
    lessons,
    study_materials,
    tts,
    wiki,
    workspaces,
)

configure_logging()
settings = get_settings()

@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    yield
    await close_shared_client()


_api_docs = os.getenv("API_DOCS") == "1"
app = FastAPI(
    title="Arsenal API",
    lifespan=lifespan,
    docs_url="/docs" if _api_docs else None,
    redoc_url="/redoc" if _api_docs else None,
    openapi_url="/openapi.json" if _api_docs else None,
)
register_exception_handlers(app)

def frontend_url(path: str) -> str:
    base = settings.frontend_origins[0].rstrip("/")
    return f"{base}{path}"


@app.get("/", include_in_schema=False)
def redirect_root() -> RedirectResponse:
    return RedirectResponse(url=frontend_url("/app"))


@app.get("/app", include_in_schema=False)
@app.get("/app/{rest:path}", include_in_schema=False)
def redirect_app(rest: str = "") -> RedirectResponse:
    path = f"/app/{rest}" if rest else "/app"
    return RedirectResponse(url=frontend_url(path))


@app.get("/login", include_in_schema=False)
def redirect_login() -> RedirectResponse:
    return RedirectResponse(url=frontend_url("/login"))


@app.get("/auth/callback", include_in_schema=False)
def redirect_auth_callback() -> RedirectResponse:
    return RedirectResponse(url=frontend_url("/auth/callback"))


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.frontend_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(email_code.router)
app.include_router(workspaces.router)
app.include_router(stages.router)
app.include_router(sources.router)
app.include_router(production_runs.router)
app.include_router(wiki.router)
app.include_router(reader.router)
app.include_router(artifacts.router)
app.include_router(assessments.router)
app.include_router(quiz_results.router)
app.include_router(atlas.router)
app.include_router(llm.router)
app.include_router(tts.router)
app.include_router(image.router)
app.include_router(assistant.router)
app.include_router(study_materials.router)
app.include_router(knowledge.router)
app.include_router(content.router)
app.include_router(calendar.router)
app.include_router(lessons.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/me", response_model=CurrentUserResponse)
async def get_me(
    user: Annotated[CurrentUser, Depends(require_approved_user)],
) -> CurrentUserResponse:
    return CurrentUserResponse(
        id=user.id,
        email=user.email,
        role=user.role,
        name=user.name,
        rank=user.rank,
    )


class AcceptApiPrefix:
    """Hosted traffic arrives as `/api/...`. Local uvicorn calls the same routes unprefixed."""

    def __init__(self, asgi_app: ASGIApp) -> None:
        self.app = asgi_app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope.get("type") == "http":
            path = scope.get("path") or ""
            if path == "/api" or path.startswith("/api/"):
                scope = dict(scope)
                trimmed = path[4:] or "/"
                scope["path"] = trimmed
                raw = scope.get("raw_path")
                if isinstance(raw, (bytes, bytearray)) and (
                    raw == b"/api" or raw.startswith(b"/api/")
                ):
                    scope["raw_path"] = raw[4:] or b"/"
        await self.app(scope, receive, send)


app.add_middleware(AcceptApiPrefix)
