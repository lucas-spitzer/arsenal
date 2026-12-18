import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from app.models.assessment import FlashcardResponse, QuizResponse, ScenarioResponse
from app.models.auth import CurrentUser
from app.models.library import LibraryCatalogResponse
from app.repositories.assessments import AssessmentIdError, AssessmentRepository
from app.repositories.wiki_entries import WIKI_ENTRY_LIST_COLUMNS, WikiEntryRepository
from app.routers.assessments import (
    catalog_for_reader,
    list_every_quiz,
    load_library_catalog,
    router,
    sign_assessment_visuals,
    with_signed_visuals,
)

NOW = "2026-01-01T00:00:00Z"


def test_library_route_is_registered() -> None:
    paths = {getattr(route, "path", "") for route in router.routes}
    assert "/workspaces/{workspace_id}/library" in paths
    assert "/workspaces/{workspace_id}/assessment-visuals" in paths


def test_wiki_list_reads_past_the_first_page() -> None:
    class Database:
        def __init__(self) -> None:
            self.calls: list[tuple[int, int]] = []

        async def select_many(self, table: str, **kwargs: Any) -> list[dict[str, Any]]:
            assert table == "wiki_entries"
            limit = int(kwargs["limit"])
            offset = int(kwargs["offset"])
            self.calls.append((limit, offset))
            if offset == 0:
                return [{"id": str(index)} for index in range(limit)]
            return [{"id": str(1000 + index)} for index in range(225)]

    database = Database()
    rows = asyncio.run(
        WikiEntryRepository(database).list_for_workspace("ws-1", limit=None),  # type: ignore[arg-type]
    )
    assert database.calls == [(1000, 0), (1000, 1000)]
    assert len(rows) == 1225


def test_wiki_list_omits_embeddings() -> None:
    assert "embedding" not in WIKI_ENTRY_LIST_COLUMNS
    assert "embedded_at" not in WIKI_ENTRY_LIST_COLUMNS
    assert "definition" in WIKI_ENTRY_LIST_COLUMNS

    class Database:
        columns = ""

        async def select_many(self, table: str, **kwargs: Any) -> list[dict[str, Any]]:
            assert table == "wiki_entries"
            self.columns = str(kwargs["columns"])
            return []

    database = Database()
    asyncio.run(WikiEntryRepository(database).list_for_workspace("ws-1"))  # type: ignore[arg-type]
    assert database.columns.split(",") == list(WIKI_ENTRY_LIST_COLUMNS)


def test_visuals_are_signed_together() -> None:
    in_flight = 0
    peak = 0

    class Storage:
        async def create_signed_url(self, *, bucket: str, path: str, expires_in: int) -> str:
            nonlocal in_flight, peak
            assert bucket == "sources"
            assert expires_in == 3600
            in_flight += 1
            peak = max(peak, in_flight)
            await asyncio.sleep(0)
            in_flight -= 1
            return f"https://files.example/{path}"

    rows = [
        {"id": "a", "visual": {"storage_path": "visuals/one.png", "kind": "diagram"}},
        {"id": "b", "visual": {"storage_path": "visuals/one.png", "kind": "diagram"}},
        {"id": "c", "visual": {"storage_path": "visuals/two.png", "kind": "icon"}},
        {"id": "d", "visual": None},
    ]
    settings = SimpleNamespace(sources_bucket="sources", signed_url_expires_seconds=3600)
    signed = asyncio.run(with_signed_visuals(rows, Storage(), settings))  # type: ignore[arg-type]

    assert peak == 2
    assert signed[0]["visual"]["url"] == "https://files.example/visuals/one.png"
    assert signed[1]["visual"]["url"] == signed[0]["visual"]["url"]
    assert signed[2]["visual"]["url"] == "https://files.example/visuals/two.png"
    assert signed[3]["visual"] is None


def test_library_catalog_loads_every_list_once() -> None:
    calls: list[str] = []

    class Sources:
        async def list_for_workspace(
            self, workspace_id: str, owner_id: str, *, phase: str | None = None
        ) -> list[dict[str, Any]]:
            calls.append(f"sources:{workspace_id}:{owner_id}")
            return [
                {
                    "id": "source-1",
                    "workspace_id": "ws-1",
                    "owner_id": "owner-1",
                    "filename": "book.pdf",
                    "slug": "book",
                    "mime_type": "application/pdf",
                    "storage_path": "sources/book.pdf",
                    "file_hash": "abc",
                    "file_size_bytes": 10,
                    "source_metadata": {},
                    "status": "ready",
                    "source_kind": "document",
                    "created_at": NOW,
                    "updated_at": NOW,
                }
            ]

    class Artifacts:
        async def list_for_workspace(self, workspace_id: str, **_: Any) -> list[dict[str, Any]]:
            calls.append(f"artifacts:{workspace_id}")
            return [
                {
                    "id": "art-1",
                    "workspace_id": "ws-1",
                    "source_id": "source-1",
                    "production_run_id": None,
                    "artifact_type": "electronic_book",
                    "format": "epub",
                    "filename": "book.epub",
                    "storage_path": "artifacts/book.epub",
                    "file_size_bytes": 20,
                    "manifest": {},
                    "origin": {},
                    "created_at": NOW,
                }
            ]

    class Wiki:
        async def list_for_workspace(self, workspace_id: str, **_: Any) -> list[dict[str, Any]]:
            calls.append(f"wiki:{workspace_id}")
            return [
                {
                    "id": "wiki-1",
                    "workspace_id": "ws-1",
                    "preferred_label": "Fire team",
                    "canonical_slug": "fire-team",
                    "definition": "Four Marines.",
                    "significance": None,
                    "category": None,
                    "items": [],
                    "pronunciation": None,
                    "aliases": [],
                    "prerequisites": [],
                    "importance": "essential",
                    "entry_kind": "term",
                    "status": "canonical",
                    "evidence": [],
                    "origin": {},
                    "created_at": NOW,
                    "updated_at": NOW,
                }
            ]

    class Assessments:
        async def list_flashcards(self, workspace_id: str, **_: Any) -> list[dict[str, Any]]:
            calls.append(f"flashcards:{workspace_id}")
            return [
                {
                    "id": "card-1",
                    "workspace_id": "ws-1",
                    "source_id": "source-1",
                    "production_run_id": None,
                    "stage_run_id": None,
                    "front": "What is a fire team?",
                    "back": "Four Marines.",
                    "difficulty": "easy",
                    "tags": [],
                    "citations": [],
                    "origin": {},
                    "visual": {
                        "kind": "diagram",
                        "placement": "back",
                        "alt": "Hill",
                        "storage_path": "visuals/hill.png",
                        "mime_type": "image/png",
                        "filename": "hill.png",
                    },
                    "created_at": NOW,
                }
            ]

        async def list_quizzes(self, workspace_id: str, **_: Any) -> list[dict[str, Any]]:
            calls.append(f"quizzes:{workspace_id}")
            return [
                {
                    "id": "quiz-1",
                    "workspace_id": "ws-1",
                    "source_id": None,
                    "lesson_id": "lesson-1",
                    "knowledge_project_id": "proj-2",
                    "production_run_id": None,
                    "stage_run_id": None,
                    "question": "Which force is the largest MAGTF?",
                    "question_type": "multiple_choice",
                    "options": ["MEF", "MEB"],
                    "correct_answer": "MEF",
                    "explanation": None,
                    "difficulty": "medium",
                    "citations": [],
                    "origin": {"source": "lesson_practice"},
                    "visual": None,
                    "created_at": NOW,
                }
            ]

        async def list_scenarios(self, workspace_id: str, **_: Any) -> list[dict[str, Any]]:
            calls.append(f"scenarios:{workspace_id}")
            return []

    class Projects:
        async def list_titles(self, workspace_id: str, *, phase: str | None = None) -> list[dict[str, Any]]:
            calls.append(f"titles:{workspace_id}")
            return [{"id": "proj-1", "source_id": "source-1", "title": "Offense"}]

    catalog = asyncio.run(
        load_library_catalog(
            workspace_id="ws-1",
            owner_id="owner-1",
            sources=Sources(),  # type: ignore[arg-type]
            artifacts=Artifacts(),  # type: ignore[arg-type]
            wiki_entries=Wiki(),  # type: ignore[arg-type]
            assessments=Assessments(),  # type: ignore[arg-type]
            projects=Projects(),  # type: ignore[arg-type]
        )
    )

    assert calls == [
        "sources:ws-1:owner-1",
        "artifacts:ws-1",
        "wiki:ws-1",
        "flashcards:ws-1",
        "quizzes:ws-1",
        "scenarios:ws-1",
        "titles:ws-1",
    ]
    assert catalog.sources[0].filename == "book.pdf"
    assert catalog.wiki_entries[0].preferred_label == "Fire team"
    assert catalog.flashcards[0].visual is not None
    assert catalog.flashcards[0].visual.url is None
    assert catalog.flashcards[0].visual.placement == "back"
    assert catalog.knowledge_titles[0].title == "Offense"
    assert catalog.quizzes[0].source_id is None
    assert catalog.quizzes[0].lesson_id == "lesson-1"


def test_library_catalog_reads_quizzes_past_the_first_page() -> None:
    class Assessments:
        def __init__(self) -> None:
            self.offsets: list[int] = []

        async def list_quizzes(
            self, workspace_id: str, *, phase: str | None = None, limit: int, offset: int
        ) -> list[dict[str, Any]]:
            assert workspace_id == "ws-1"
            assert limit == 200
            self.offsets.append(offset)
            if offset == 0:
                return [_quiz(index) for index in range(limit)]
            return [_quiz(index) for index in range(3)]

        async def list_flashcards(self, workspace_id: str, **_: Any) -> list[dict[str, Any]]:
            return []

        async def list_scenarios(self, workspace_id: str, **_: Any) -> list[dict[str, Any]]:
            return []

    assessments = Assessments()
    rows = asyncio.run(list_every_quiz(assessments, "ws-1"))  # type: ignore[arg-type]

    assert assessments.offsets == [0, 200]
    assert len(rows) == 203
    assert rows[0]["id"] == "quiz-0"
    assert rows[-1]["id"] == "quiz-2"


def test_sign_assessment_visuals_skips_flashcards_for_students() -> None:
    class Assessments:
        def __init__(self) -> None:
            self.tables: list[str] = []

        async def list_visuals_by_ids(
            self, table: str, workspace_id: str, ids: list[str]
        ) -> list[dict[str, Any]]:
            assert workspace_id == "ws-1"
            self.tables.append(table)
            return [
                {
                    "id": ids[0],
                    "visual": {"storage_path": f"visuals/{table}.png", "placement": "stem", "kind": "diagram"},
                }
            ]

    class Storage:
        async def create_signed_url(self, *, bucket: str, path: str, expires_in: int) -> str:
            assert bucket == "sources"
            assert expires_in == 3600
            return f"https://files.example/{path}"

    settings = SimpleNamespace(sources_bucket="sources", signed_url_expires_seconds=3600)
    student = CurrentUser(id="student-1", email="s@example.com", role="student")
    visuals = asyncio.run(
        sign_assessment_visuals(
            workspace_id="ws-1",
            user=student,
            assessments=Assessments(),  # type: ignore[arg-type]
            storage=Storage(),  # type: ignore[arg-type]
            settings=settings,  # type: ignore[arg-type]
            flashcard_ids=["card-1"],
            quiz_ids=["quiz-1"],
            scenario_ids=[],
        )
    )
    assert [item.id for item in visuals] == ["quiz-1"]
    assert visuals[0].url == "https://files.example/visuals/quizzes.png"


def _quiz(index: int) -> dict[str, Any]:
    return {
        "id": f"quiz-{index}",
        "workspace_id": "ws-1",
        "source_id": None,
        "lesson_id": "lesson-1",
        "question": "Question",
        "question_type": "multiple_choice",
        "options": ["A", "B"],
        "correct_answer": "A",
        "difficulty": "medium",
        "citations": [],
        "origin": {"source": "lesson_practice"},
        "created_at": NOW,
    }


def test_student_catalog_omits_answer_keys() -> None:
    quiz = QuizResponse.model_validate(
        {
            **_quiz(0),
            "production_run_id": None,
            "stage_run_id": None,
            "explanation": "The largest MAGTF.",
            "answer_pool": {"correct": ["A"], "distractors": []},
            "evaluation_criteria": ["name the force"],
        }
    )
    scenario = ScenarioResponse.model_validate(
        {
            "id": "sc-1",
            "workspace_id": "ws-1",
            "source_id": None,
            "production_run_id": None,
            "stage_run_id": None,
            "title": "Ambush",
            "prompt": "What do you do?",
            "context": None,
            "evaluation_criteria": ["seek cover"],
            "rubric": {"pass": "seeks cover"},
            "difficulty": "medium",
            "citations": [],
            "origin": {},
            "created_at": NOW,
        }
    )
    flashcard = FlashcardResponse.model_validate(
        {
            "id": "card-1",
            "workspace_id": "ws-1",
            "source_id": None,
            "production_run_id": None,
            "stage_run_id": None,
            "front": "MEF",
            "back": "Marine Expeditionary Force",
            "difficulty": "easy",
            "tags": [],
            "citations": [],
            "origin": {},
            "created_at": NOW,
        }
    )
    catalog = LibraryCatalogResponse(
        sources=[],
        artifacts=[],
        wiki_entries=[],
        flashcards=[flashcard],
        quizzes=[quiz],
        scenarios=[scenario],
        knowledge_titles=[],
    )
    student = CurrentUser(id="student-1", email="s@example.com", role="student")
    hidden = catalog_for_reader(catalog, student)
    assert hidden.flashcards == []
    assert hidden.quizzes[0].question == "Question"
    assert hidden.quizzes[0].options == ["A", "B"]
    assert hidden.quizzes[0].explanation == "The largest MAGTF."
    assert hidden.quizzes[0].correct_answer == ""
    assert hidden.quizzes[0].answer_pool == {}
    assert hidden.quizzes[0].evaluation_criteria == []
    assert hidden.scenarios[0].prompt == "What do you do?"
    assert hidden.scenarios[0].evaluation_criteria == []
    assert hidden.scenarios[0].rubric is None

    admin = CurrentUser(id="admin-1", email="a@example.com", role="admin")
    kept = catalog_for_reader(catalog, admin)
    assert kept.flashcards[0].back == "Marine Expeditionary Force"
    assert kept.quizzes[0].correct_answer == "A"
    assert kept.scenarios[0].rubric == {"pass": "seeks cover"}


def test_id_lookup_rejects_a_non_uuid_before_querying() -> None:
    class Database:
        def __init__(self) -> None:
            self.called = False

        async def select_many(self, table: str, **kwargs: Any) -> list[dict[str, Any]]:
            self.called = True
            return []

    database = Database()
    repository = AssessmentRepository(database)  # type: ignore[arg-type]
    with pytest.raises(AssessmentIdError):
        asyncio.run(repository.list_visuals_by_ids("quizzes", "ws-1", ["not-a-uuid"]))
    assert database.called is False

    quiz_id = "11111111-1111-4111-8111-111111111111"

    class Recording:
        filters: dict[str, str] = {}

        async def select_many(self, table: str, **kwargs: Any) -> list[dict[str, Any]]:
            assert table == "quizzes"
            self.filters = kwargs["filters"]
            return []

    recording = Recording()
    asyncio.run(
        AssessmentRepository(recording).list_quizzes_by_ids("ws-1", [quiz_id.upper()])  # type: ignore[arg-type]
    )
    assert recording.filters["id"] == f"in.({quiz_id})"
