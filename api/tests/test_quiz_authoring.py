import asyncio
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.dependencies.auth import require_approved_user
from app.dependencies.services import get_assessment_repository, get_quiz_authoring_service
from app.models.auth import CurrentUser
from app.qngen.quiz_authoring import QuizAuthoringService
from app.repositories.assessments import AssessmentRepository
from app.routers import assessments

CREATED = datetime(2026, 9, 1, tzinfo=UTC)

CHOICE = {
    "question": "What is the mission of the Marine Corps?",
    "format": "multiple_choice",
    "answer_pool": {
        "correct": ["To make Marines and win battles"],
        "distractors": [{"text": "To hold ceremonies", "misconception": ""}],
        "show_count": 2,
    },
    "explanation": "Title 10.",
    "difficulty": "medium",
    "bloom_level": "remember",
}


def _quiz(quiz_id: str = "q-1", owner_id: str = "admin-1", workspace_id: str = "ws-1") -> dict[str, Any]:
    return {
        "id": quiz_id,
        "workspace_id": workspace_id,
        "owner_id": owner_id,
        "source_id": "src-1",
        "lesson_id": None,
        "knowledge_project_id": None,
        "production_run_id": None,
        "stage_run_id": None,
        "item_id": None,
        "subtype": "multiple_choice",
        "question": "Old stem",
        "question_type": "multiple_choice",
        "options": ["Old"],
        "correct_answer": "Old",
        "answer_pool": {},
        "evaluation_criteria": [],
        "bloom_level": None,
        "explanation": None,
        "difficulty": "easy",
        "citations": [],
        "origin": {"source": "book_practice"},
        "visual": None,
        "created_at": CREATED,
    }


class FakeAssessments:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows = {str(row["id"]): row for row in rows}
        self.updated: list[tuple[str, str]] = []
        self.deleted: list[tuple[str, str]] = []

    async def get_quiz_for_owner(self, quiz_id: str, owner_id: str) -> dict[str, Any] | None:
        row = self.rows.get(quiz_id)
        if row is None or row.get("owner_id") != owner_id:
            return None
        return row

    async def update_quiz(
        self,
        quiz_id: str,
        workspace_id: str,
        changes: dict[str, Any],
    ) -> dict[str, Any] | None:
        row = self.rows.get(quiz_id)
        if row is None or row["workspace_id"] != workspace_id:
            return None
        self.updated.append((quiz_id, workspace_id))
        row.update(changes)
        return row

    async def delete_quiz(self, quiz_id: str, workspace_id: str) -> None:
        row = self.rows.get(quiz_id)
        if row is None or row["workspace_id"] != workspace_id:
            return
        self.deleted.append((quiz_id, workspace_id))
        del self.rows[quiz_id]


class RecordingDb:
    def __init__(self) -> None:
        self.updates: list[dict[str, Any]] = []
        self.deletes: list[dict[str, Any]] = []

    async def update(self, table: str, *, filters: dict[str, str], payload: dict[str, Any]) -> list[dict[str, Any]]:
        self.updates.append({"table": table, "filters": filters, "payload": payload})
        return []

    async def delete(self, table: str, *, filters: dict[str, str]) -> None:
        self.deletes.append({"table": table, "filters": filters})


def _client(user: CurrentUser, repo: FakeAssessments) -> TestClient:
    app = FastAPI()
    app.include_router(assessments.router)
    app.dependency_overrides[require_approved_user] = lambda: user
    app.dependency_overrides[get_assessment_repository] = lambda: repo
    app.dependency_overrides[get_quiz_authoring_service] = lambda: QuizAuthoringService(repo)  # type: ignore[arg-type]
    return TestClient(app)


def test_admin_update_renders_the_pool_and_leaves_provenance() -> None:
    repo = FakeAssessments([_quiz()])
    admin = CurrentUser(id="admin-1", email="admin@example.com", role="admin")
    response = _client(admin, repo).patch("/quizzes/q-1", json=CHOICE)

    assert response.status_code == 200
    body = response.json()
    assert body["question"] == "What is the mission of the Marine Corps?"
    assert body["correct_answer"] == "To make Marines and win battles"
    assert set(body["options"]) == {"To make Marines and win battles", "To hold ceremonies"}
    assert body["question_type"] == "multiple_choice"
    assert body["subtype"] == "multiple_choice"
    assert body["difficulty"] == "medium"
    assert body["bloom_level"] == "remember"
    assert body["explanation"] == "Title 10."
    assert body["source_id"] == "src-1"
    assert body["origin"] == {"source": "book_practice"}
    assert repo.updated == [("q-1", "ws-1")]


def test_admin_update_rejects_an_empty_stem_and_a_bad_pool() -> None:
    repo = FakeAssessments([_quiz()])
    admin = CurrentUser(id="admin-1", email="admin@example.com", role="admin")
    client = _client(admin, repo)

    empty = client.patch("/quizzes/q-1", json={**CHOICE, "question": "   "})
    bad_pool = client.patch(
        "/quizzes/q-1",
        json={**CHOICE, "answer_pool": {"correct": ["Only one"], "distractors": [], "show_count": 2}},
    )

    assert empty.status_code == 400
    assert bad_pool.status_code == 400
    assert repo.rows["q-1"]["question"] == "Old stem"
    assert repo.updated == []


def test_admin_update_writes_short_answer_criteria() -> None:
    repo = FakeAssessments([_quiz()])
    admin = CurrentUser(id="admin-1", email="admin@example.com", role="admin")
    response = _client(admin, repo).patch(
        "/quizzes/q-1",
        json={
            "question": "Name the mission.",
            "format": "short_answer",
            "evaluation_criteria": ["Mentions winning battles"],
            "explanation": None,
            "difficulty": "hard",
            "bloom_level": "remember",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["question_type"] == "short_answer"
    assert body["options"] == []
    assert body["correct_answer"] == ""
    assert body["evaluation_criteria"] == ["Mentions winning battles"]
    assert body["source_id"] == "src-1"


def test_student_cannot_update_or_delete_a_quiz() -> None:
    repo = FakeAssessments([_quiz()])
    student = CurrentUser(id="student-1", email="student@example.com", role="student")
    client = _client(student, repo)

    assert client.patch("/quizzes/q-1", json=CHOICE).status_code == 403
    assert client.delete("/quizzes/q-1").status_code == 403
    assert repo.rows["q-1"]["question"] == "Old stem"


def test_another_workspace_quiz_is_not_found() -> None:
    repo = FakeAssessments([_quiz(owner_id="admin-2", workspace_id="ws-2")])
    admin = CurrentUser(id="admin-1", email="admin@example.com", role="admin")
    client = _client(admin, repo)

    assert client.patch("/quizzes/q-1", json=CHOICE).status_code == 404
    assert client.delete("/quizzes/q-1").status_code == 404
    assert "q-1" in repo.rows


def test_admin_delete_removes_the_row() -> None:
    repo = FakeAssessments([_quiz()])
    admin = CurrentUser(id="admin-1", email="admin@example.com", role="admin")
    client = _client(admin, repo)

    deleted = client.delete("/quizzes/q-1")
    missing = client.delete("/quizzes/q-1")

    assert deleted.status_code == 204
    assert missing.status_code == 404
    assert repo.deleted == [("q-1", "ws-1")]
    assert "q-1" not in repo.rows


def test_repository_writes_are_scoped_to_the_workspace() -> None:
    db = RecordingDb()
    repo = AssessmentRepository(db)  # type: ignore[arg-type]

    asyncio.run(repo.update_quiz("q-1", "ws-1", {"question": "Hi"}))
    asyncio.run(repo.delete_quiz("q-1", "ws-1"))

    assert db.updates[0]["filters"] == {"id": "eq.q-1", "workspace_id": "eq.ws-1"}
    assert db.deletes[0]["filters"] == {"id": "eq.q-1", "workspace_id": "eq.ws-1"}
