"""Phase labels catalog rows and score events. Profile AP still adds every phase."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.dependencies.phase import read_phase
from app.models.workspace import WorkspaceResponse
from app.phase import phase_filter, with_phase
from app.repositories.knowledge_projects import KnowledgeProjectRepository
from app.repositories.lessons import LessonRepository
from app.repositories.retrieval import RetrievalRepository
from app.repositories.sources import SourceRepository
from app.services.atlas import AtlasService
from app.services.retrieval import RetrievalService
from app.worker.db import WorkerDatabase

SCHEMA = Path(__file__).resolve().parents[2] / "supabase" / "setup" / "02-schema.sql"


class RecordingDatabase:
    def __init__(self, rows: list[dict[str, Any]] | None = None) -> None:
        self.rows = rows or []
        self.filters: dict[str, Any] | None = None
        self.inserted: Any = None
        self.rpc_calls: list[tuple[str, dict[str, Any]]] = []

    async def select_many(self, table: str, **kwargs: Any) -> list[dict[str, Any]]:
        self.filters = kwargs.get("filters")
        owned = [row for row in self.rows if row.get("table", table) == table]
        phase = (self.filters or {}).get("phase")
        if phase == "eq.II":
            return [row for row in owned if row.get("phase") == "II"]
        if phase == "eq.I":
            return [row for row in owned if row.get("phase", "I") == "I"]
        return owned

    async def select_one(self, table: str, **kwargs: Any) -> dict[str, Any] | None:
        return {"id": "proj-2", "phase": "II"}

    async def insert(self, table: str, payload: Any) -> list[dict[str, Any]]:
        self.inserted = payload
        rows = payload if isinstance(payload, list) else [payload]
        return rows

    async def rpc(self, name: str, body: dict[str, Any]) -> list[dict[str, Any]]:
        self.rpc_calls.append((name, body))
        if body.get("p_phase") == "II":
            return []
        return [
            {
                "id": "wiki-1",
                "preferred_label": "Phase I term",
                "canonical_slug": "phase-i",
                "definition": "Already studied.",
                "similarity": 0.8,
            }
        ]


def _workspace(name: str) -> WorkspaceResponse:
    now = datetime(2026, 11, 1, tzinfo=UTC)
    return WorkspaceResponse(
        id="ws",
        owner_id="owner",
        name=name,
        slug="ws",
        description=None,
        status="active",
        created_at=now,
        updated_at=now,
    )


def test_read_phase_ignores_other_workspaces() -> None:
    assert read_phase(_workspace("Personal notes"), "II") is None
    assert read_phase(_workspace("The Basic School"), "II") == "II"
    assert read_phase(_workspace("The Basic School"), None) is None


def test_phase_two_list_hides_backfilled_rows() -> None:
    database = RecordingDatabase(
        [
            {"id": "src-1", "phase": "I", "table": "sources"},
            {"id": "lesson-1", "phase": "I", "table": "lessons"},
        ]
    )
    sources = asyncio.run(
        SourceRepository(database).list_for_workspace("ws", "owner", phase="II"),  # type: ignore[arg-type]
    )
    lessons = asyncio.run(
        LessonRepository(database).list_with_children("ws", phase="I"),  # type: ignore[arg-type]
    )

    assert sources == []
    assert database.filters is not None
    assert "phase" in phase_filter("II")
    assert [row["id"] for row in lessons] == ["lesson-1"]


def test_create_stores_the_requested_phase_and_a_child_copies_it() -> None:
    database = RecordingDatabase()
    created = asyncio.run(
        LessonRepository(database).create(with_phase({"workspace_id": "ws", "title": "Class"}, "II")),  # type: ignore[arg-type]
    )
    copied = asyncio.run(
        KnowledgeProjectRepository(database).insert_rows(  # type: ignore[arg-type]
            "quizzes",
            [{"workspace_id": "ws", "knowledge_project_id": "proj-2", "question": "Why?"}],
        ),
    )

    assert created["phase"] == "II"
    assert copied[0]["phase"] == "II"


def test_worker_copies_the_parent_source_phase() -> None:
    database = WorkerDatabase.__new__(WorkerDatabase)
    source_id = "11111111-1111-4111-8111-111111111111"

    def request(method: str, table: str, **kwargs: Any) -> list[dict[str, Any]]:
        assert table == "sources"
        assert kwargs["params"]["id"] == f"in.({source_id})"
        return [{"id": source_id, "phase": "II"}]

    database._request = request  # type: ignore[method-assign]
    stamped = database._stamp_phase(
        [{"preferred_label": "Term", "evidence": [{"source_id": source_id}]}],
    )
    assert stamped[0]["phase"] == "II"


def test_retrieval_asks_only_for_the_thread_phase() -> None:
    database = RecordingDatabase()
    rows = asyncio.run(
        RetrievalRepository(database).match_wiki_entries(  # type: ignore[arg-type]
            embedding=[0.1],
            workspace_id="ws",
            threshold=0.2,
            count=4,
            phase="II",
        ),
    )
    assert rows == []
    assert database.rpc_calls[0][1]["p_phase"] == "II"

    class Repo:
        def __init__(self) -> None:
            self.phase: str | None = None

        async def match_segments(self, **kwargs: Any) -> list[dict[str, Any]]:
            self.phase = kwargs.get("phase")
            return []

        async def match_wiki_entries(self, **kwargs: Any) -> list[dict[str, Any]]:
            assert kwargs.get("phase") == "II"
            return []

        async def match_lesson_chunks(self, **kwargs: Any) -> list[dict[str, Any]]:
            assert kwargs.get("phase") == "II"
            return []

    repo = Repo()
    asyncio.run(
        RetrievalService(repo, embedding_client=_Embedder(), lesson_count=1).retrieve(  # type: ignore[arg-type]
            "what changed",
            "ws",
            phase="II",
        ),
    )
    schema = SCHEMA.read_text(encoding="utf-8")
    assert "and (p_phase is null or w.phase = p_phase)" in schema


class _Embedder:
    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[0.2] for _ in texts]


def test_phase_two_points_raise_profile_ap_and_stay_off_the_phase_one_board() -> None:
    events = [
        {"user_id": "user-1", "quiz_id": "q-1", "points": 10, "phase": "I", "created_at": "2026-01-01T00:00:00+00:00"},
        {"user_id": "user-1", "quiz_id": "q-2", "points": 4, "phase": "II", "created_at": "2026-02-01T00:00:00+00:00"},
    ]
    quizzes = [
        {"id": "q-1", "phase": "I"},
        {"id": "q-2", "phase": "II"},
    ]

    class Atlas:
        async def list_score_events_for_user(self, workspace_id: str, user_id: str) -> list[dict[str, Any]]:
            return events

        async def list_progress_for_user(self, workspace_id: str, user_id: str) -> list[dict[str, Any]]:
            return []

        async def list_answers_for_user(self, workspace_id: str, user_id: str) -> list[dict[str, Any]]:
            return []

        async def list_score_events_for_workspace(self, workspace_id: str) -> list[dict[str, Any]]:
            return events

        async def list_progress_for_workspace(self, workspace_id: str) -> list[dict[str, Any]]:
            return []

        async def list_answers_for_workspace(self, workspace_id: str) -> list[dict[str, Any]]:
            return []

        async def list_approved_roster(self) -> list[dict[str, Any]]:
            return [{"email": "a@example.com", "name": "A", "role": "student", "rank": None}]

        async def get_competition(self, workspace_id: str, phase: str = "I") -> None:
            return None

    class Assessments:
        def __init__(self, db: RecordingDatabase) -> None:
            self.db = db

        async def list_quizzes(self, workspace_id: str, **kwargs: Any) -> list[dict[str, Any]]:
            return quizzes

    service = AtlasService(
        atlas=Atlas(),  # type: ignore[arg-type]
        assessments=Assessments(RecordingDatabase()),  # type: ignore[arg-type]
        sources=object(),  # type: ignore[arg-type]
        lessons=object(),  # type: ignore[arg-type]
        db=object(),  # type: ignore[arg-type]
        settings=object(),  # type: ignore[arg-type]
        clock=lambda: datetime(2026, 3, 1, tzinfo=UTC),
    )

    async def identities() -> list[dict[str, Any]]:
        return [{"id": "user-1", "email": "a@example.com"}]

    service._list_auth_users = identities  # type: ignore[method-assign]
    profile = asyncio.run(service._stats_for_user("ws", "user-1"))
    board = asyncio.run(service._build_leaderboard("ws"))

    assert profile.lifetime_ap == 14
    assert board[0].lifetime_ap == 10
    phase_two = asyncio.run(service._build_leaderboard("ws", phase="II"))
    assert phase_two[0].lifetime_ap == 4
