import asyncio
from datetime import UTC, datetime
from typing import Any

import pytest

from app.models.atlas import AnswerSubmitRequest, LeaderboardEntry
from app.models.auth import CurrentUser
from app.services.atlas import AtlasError, AtlasService, competition_closed
from app.services.short_answer_grading import ShortAnswerGrade

ENDS_AT = "2026-12-01T03:00:00+00:00"
BEFORE_END = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
AFTER_END = datetime(2026, 12, 1, 3, 0, tzinfo=UTC)

QUIZ = {
    "id": "q-1",
    "workspace_id": "ws-1",
    "question": "Capital of France?",
    "options": ["Paris", "Rome"],
    "correct_answer": "Paris",
    "explanation": "It is Paris.",
}
STUDENT = CurrentUser(id="student-1", email="s@example.com", role="student")


class _Atlas:
    def __init__(self, *, existing: dict[str, Any] | None = None, lose_freeze_race: bool = False) -> None:
        self.existing = existing
        self.lose_freeze_race = lose_freeze_race
        self.calls: list[str] = []
        self.attempt_updates: list[dict[str, Any]] = []
        self.events: list[dict[str, Any]] = []
        self.answers: list[dict[str, Any]] = []
        self.competition: dict[str, Any] = {
            "workspace_id": "ws-1",
            "student_access": True,
            "ends_at": ENDS_AT,
            "finalized_at": None,
            "final_standings": None,
        }

    async def get_competition(self, workspace_id: str, phase: str = "I") -> dict[str, Any]:
        self.calls.append("get_competition")
        return dict(self.competition)

    async def finalize_competition_if_open(self, workspace_id: str, payload: dict[str, Any]) -> dict[str, Any] | None:
        self.calls.append("finalize_competition_if_open")
        if self.lose_freeze_race:
            self.competition.update(payload)
            return None
        if self.competition["finalized_at"]:
            return None
        self.competition.update(payload)
        return dict(self.competition)

    async def get_attempt(self, attempt_id: str, workspace_id: str, user_id: str) -> dict[str, Any]:
        self.calls.append("get_attempt")
        return {
            "id": attempt_id,
            "status": "in_progress",
            "correct_count": 3,
            "points_earned": 20,
            "questions": getattr(self, "questions", None)
            or [
                {"quiz_id": "q-0", "question": "Earlier", "options": ["A", "B"]},
                {"quiz_id": "q-1", "question": QUIZ["question"], "options": QUIZ["options"]},
            ],
        }

    async def get_answer(self, attempt_id: str, quiz_id: str) -> dict[str, Any] | None:
        self.calls.append("get_answer")
        return self.existing

    async def get_progress(self, user_id: str, quiz_id: str) -> dict[str, Any] | None:
        self.calls.append("get_progress")
        return None

    async def upsert_progress(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.calls.append("upsert_progress")
        return payload

    async def insert_answer(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.calls.append("insert_answer")
        self.answers.append(payload)
        return {"id": "answer-1", **payload}

    async def insert_score_events(self, rows: list[dict[str, Any]]) -> None:
        self.calls.append("insert_score_events")
        self.events.extend(rows)

    async def update_attempt(self, attempt_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        self.calls.append("update_attempt")
        self.attempt_updates.append(payload)
        return {"id": attempt_id, **payload}

    async def list_answers_for_attempt(self, attempt_id: str) -> list[dict[str, Any]]:
        raise AssertionError("submit should not re-read every answer in the exam")

    async def list_score_points_for_user(self, workspace_id: str, user_id: str) -> list[dict[str, Any]]:
        self.calls.append("list_score_points_for_user")
        return [{"points": 100}, *({"points": row["points"]} for row in self.events)]


class _Assessments:
    def __init__(self, quiz: dict[str, Any] | None = None) -> None:
        self.calls = 0
        self.quiz = QUIZ if quiz is None else quiz

    async def get_quiz(self, quiz_id: str, workspace_id: str) -> dict[str, Any]:
        self.calls += 1
        return self.quiz


def _service(
    atlas: _Atlas,
    *,
    now: datetime = BEFORE_END,
    quiz: dict[str, Any] | None = None,
) -> tuple[AtlasService, _Assessments]:
    assessments = _Assessments(quiz)
    service = AtlasService(
        atlas=atlas,  # type: ignore[arg-type]
        assessments=assessments,  # type: ignore[arg-type]
        sources=None,  # type: ignore[arg-type]
        lessons=None,  # type: ignore[arg-type]
        db=None,  # type: ignore[arg-type]
        settings=None,  # type: ignore[arg-type]
        clock=lambda: now,
    )

    async def standings(workspace_id: str) -> list[LeaderboardEntry]:
        atlas.calls.append("build_leaderboard")
        return [
            LeaderboardEntry(
                rank=1, user_id="student-1", name="Student", lifetime_ap=120, concepts_mastered=2, accuracy=80
            )
        ]

    service._build_leaderboard = standings  # type: ignore[method-assign]
    return service, assessments


def _submit(service: AtlasService, selected_index: int) -> Any:
    return asyncio.run(
        service.submit_exam_answer(
            user=STUDENT,
            workspace_id="ws-1",
            attempt_id="attempt-1",
            payload=AnswerSubmitRequest(
                quiz_id="q-1",
                question=QUIZ["question"],
                options=QUIZ["options"],
                selected_index=selected_index,
            ),
        )
    )


def test_correct_answer_adds_to_the_attempt_row_totals() -> None:
    atlas = _Atlas()
    service, assessments = _service(atlas)

    result = _submit(service, 0)

    assert result.correct is True
    assert result.points_total > 0
    assert result.attempt_correct_count == 4
    assert result.attempt_points_earned == 20 + result.points_total
    assert atlas.attempt_updates == [{"correct_count": 4, "points_earned": 20 + result.points_total}]
    assert result.lifetime_ap == 100 + result.points_total
    assert assessments.calls == 1
    assert atlas.calls.count("get_progress") == 1


PHASES = ["Care Under Fire", "Tactical Field Care", "Tactical Evacuation Care", "Care on the Move"]


def test_multiple_selection_is_correct_only_when_the_set_matches() -> None:
    quiz = {
        "id": "q-1",
        "workspace_id": "ws-1",
        "subtype": "multiple_select",
        "question_type": "multiple_select",
        "question": "What are the phases of TCCC? (Choose all that apply)",
        "options": PHASES,
        "correct_answer": "Care Under Fire; Tactical Field Care; Tactical Evacuation Care",
        "explanation": "Three phases.",
        "answer_pool": {
            "correct": PHASES[:3],
            "distractors": [{"text": "Care on the Move", "misconception": "Not a phase."}],
            "show_count": 4,
        },
    }
    atlas = _Atlas()
    atlas.questions = [
        {"quiz_id": "q-1", "question": quiz["question"], "options": PHASES, "subtype": "multiple_select"},
    ]
    service, _assessments = _service(atlas, quiz=quiz)

    missing = asyncio.run(
        service.submit_exam_answer(
            user=STUDENT,
            workspace_id="ws-1",
            attempt_id="attempt-1",
            payload=AnswerSubmitRequest(
                quiz_id="q-1",
                question=quiz["question"],
                options=PHASES,
                selected_indices=[1],
            ),
        )
    )
    assert missing.correct is False
    assert set(missing.correct_options) == set(PHASES[:3])
    assert atlas.events == []
    assert atlas.answers[-1]["selected_index"] is None
    assert atlas.answers[-1]["selected_indices"] == [1]

    complete = asyncio.run(
        service.submit_exam_answer(
            user=STUDENT,
            workspace_id="ws-1",
            attempt_id="attempt-2",
            payload=AnswerSubmitRequest(
                quiz_id="q-1",
                question=quiz["question"],
                options=PHASES,
                selected_indices=[0, 1, 2],
            ),
        )
    )
    assert complete.correct is True
    assert set(complete.correct_options) == set(PHASES[:3])
    assert atlas.answers[-1]["selected_indices"] == [0, 1, 2]
    assert atlas.answers[-1]["is_correct"] is True


def test_wrong_answer_keeps_attempt_points_and_writes_no_events() -> None:
    atlas = _Atlas()
    service, _ = _service(atlas)

    result = _submit(service, 1)

    assert result.correct is False
    assert result.right_answer == "Paris"
    assert atlas.attempt_updates == [{"correct_count": 3, "points_earned": 20}]
    assert "insert_score_events" not in atlas.calls
    assert result.lifetime_ap == 100


SHORT_QUIZ = {
    "id": "q-1",
    "workspace_id": "ws-1",
    "question": "What is friction?",
    "question_type": "short_answer",
    "subtype": "short_answer",
    "options": [],
    "correct_answer": "",
    "explanation": "Friction resists motion.",
    "evaluation_criteria": ["Names the force that resists action"],
}


def test_short_answer_exam_submit_stores_feedback(monkeypatch: pytest.MonkeyPatch) -> None:
    atlas = _Atlas()
    atlas.questions = [
        {"quiz_id": "q-1", "question": SHORT_QUIZ["question"], "options": [], "subtype": "short_answer"},
    ]
    service, _assessments = _service(atlas, quiz=SHORT_QUIZ)

    def grade(**kwargs: Any) -> ShortAnswerGrade:
        assert kwargs["learner_answer"] == "Friction resists action."
        return ShortAnswerGrade(
            passed=True,
            feedback="You named the resisting force.",
            met_criteria=["Names the force that resists action"],
            missed_criteria=[],
        )

    monkeypatch.setattr("app.services.atlas.grade_short_answer", grade)

    result = asyncio.run(
        service.submit_exam_answer(
            user=STUDENT,
            workspace_id="ws-1",
            attempt_id="attempt-1",
            payload=AnswerSubmitRequest(
                quiz_id="q-1",
                question=SHORT_QUIZ["question"],
                options=[],
                response="Friction resists action.",
            ),
        )
    )

    assert result.correct is True
    assert result.feedback == "You named the resisting force."
    assert result.explanation == "Friction resists motion."
    assert result.points_total > 0
    assert atlas.answers[-1]["response"] == "Friction resists action."
    assert atlas.answers[-1]["feedback"] == "You named the resisting force."
    assert atlas.answers[-1]["selected_index"] is None


def test_short_answer_grading_failure_does_not_record(monkeypatch: pytest.MonkeyPatch) -> None:
    atlas = _Atlas()
    atlas.questions = [
        {"quiz_id": "q-1", "question": SHORT_QUIZ["question"], "options": [], "subtype": "short_answer"},
    ]
    service, _assessments = _service(atlas, quiz=SHORT_QUIZ)

    def grade(**kwargs: Any) -> ShortAnswerGrade:
        raise RuntimeError("grader down")

    monkeypatch.setattr("app.services.atlas.grade_short_answer", grade)

    with pytest.raises(AtlasError, match="Could not grade that answer"):
        asyncio.run(
            service.submit_exam_answer(
                user=STUDENT,
                workspace_id="ws-1",
                attempt_id="attempt-1",
                payload=AnswerSubmitRequest(
                    quiz_id="q-1",
                    question=SHORT_QUIZ["question"],
                    options=[],
                    response="Friction resists action.",
                ),
            )
        )

    assert atlas.answers == []
    assert "insert_answer" not in atlas.calls


def test_repeat_submit_returns_the_saved_result_without_writing() -> None:
    atlas = _Atlas(existing={"is_correct": True, "points_awarded": 10, "feedback": None})
    service, _ = _service(atlas)

    result = _submit(service, 0)

    assert result.correct is True
    assert result.points_total == 10
    assert result.newly_mastered is False
    assert not {"upsert_progress", "insert_answer", "update_attempt"} & set(atlas.calls)


def test_competition_closes_at_its_end_time_or_when_frozen() -> None:
    open_row = {"ends_at": ENDS_AT, "finalized_at": None}
    assert competition_closed(open_row, BEFORE_END) is False
    assert competition_closed(open_row, AFTER_END) is True
    assert competition_closed({"ends_at": "2026-12-01T03:00:00Z"}, AFTER_END) is True
    assert competition_closed({"ends_at": ENDS_AT, "finalized_at": "2026-11-29T00:00:00Z"}, BEFORE_END) is True


def test_answer_before_the_end_time_still_scores_and_does_not_freeze() -> None:
    atlas = _Atlas()
    service, _ = _service(atlas, now=BEFORE_END)

    result = _submit(service, 0)

    assert result.points_total > 0
    assert "insert_score_events" in atlas.calls
    assert "finalize_competition_if_open" not in atlas.calls


def test_answer_after_the_end_time_still_scores_the_profile() -> None:
    atlas = _Atlas()
    service, _ = _service(atlas, now=AFTER_END)

    result = _submit(service, 0)

    assert result.correct is True
    assert result.points_total == 5
    assert [(row.event_type, row.points) for row in result.points_awarded] == [("first_correct", 5)]
    assert result.newly_mastered is False
    assert result.lifetime_ap == 105
    assert "insert_score_events" in atlas.calls
    assert {"upsert_progress", "insert_answer"} <= set(atlas.calls)
    assert atlas.attempt_updates == [{"correct_count": 4, "points_earned": 25}]


def test_first_read_after_the_end_time_freezes_the_standings_once() -> None:
    atlas = _Atlas()
    service, _ = _service(atlas, now=AFTER_END)

    first = asyncio.run(service.leaderboard(user=STUDENT, workspace_id="ws-1"))
    second = asyncio.run(service.leaderboard(user=STUDENT, workspace_id="ws-1"))

    assert first.finalized is True
    assert second.finalized is True
    assert [entry.lifetime_ap for entry in second.entries] == [120]
    assert atlas.calls.count("finalize_competition_if_open") == 1
    assert atlas.calls.count("build_leaderboard") == 1


def test_losing_the_freeze_race_reads_the_snapshot_the_other_request_wrote() -> None:
    atlas = _Atlas(lose_freeze_race=True)
    service, _ = _service(atlas, now=AFTER_END)

    board = asyncio.run(service.leaderboard(user=STUDENT, workspace_id="ws-1"))

    assert board.finalized is True
    assert [entry.lifetime_ap for entry in board.entries] == [120]


LATE_CLOCK = datetime(2026, 12, 3, 0, 0, tzinfo=UTC)
DURING = "2026-11-30T12:00:00+00:00"
DURING_LATER = "2026-11-30T18:00:00+00:00"
AFTER_POINTS = "2026-12-02T12:00:00+00:00"


class _BoardQuizzes:
    async def list_quizzes(self, workspace_id: str, **kwargs: Any) -> list[dict[str, Any]]:
        return []


class _BoardAtlas:
    def __init__(self) -> None:
        self.competition: dict[str, Any] = {
            "workspace_id": "ws-1",
            "student_access": True,
            "starts_at": "2026-11-01T00:00:00+00:00",
            "ends_at": ENDS_AT,
            "platoon_goal": None,
            "finalized_at": None,
            "final_standings": None,
            "updated_at": "2026-11-01T00:00:00+00:00",
        }
        self.events = [
            {"user_id": "student-1", "points": 10, "created_at": DURING},
            {"user_id": "student-1", "points": 5, "created_at": ENDS_AT},
            {"user_id": "student-1", "points": 50, "created_at": AFTER_POINTS},
            {"user_id": "student-2", "points": 20, "created_at": DURING_LATER},
        ]
        self.progress = [
            {"user_id": "student-1", "quiz_id": "q1", "mastered_at": DURING},
            {"user_id": "student-1", "quiz_id": "q2", "mastered_at": ENDS_AT},
        ]
        self.answers = [
            {"user_id": "student-1", "is_correct": True, "submitted_at": DURING},
            {"user_id": "student-1", "is_correct": False, "submitted_at": AFTER_POINTS},
            {"user_id": "student-2", "is_correct": True, "submitted_at": DURING_LATER},
        ]

    async def get_competition(self, workspace_id: str, phase: str = "I") -> dict[str, Any]:
        return dict(self.competition)

    async def finalize_competition_if_open(self, workspace_id: str, payload: dict[str, Any]) -> dict[str, Any] | None:
        if self.competition["finalized_at"]:
            return None
        self.competition.update(payload)
        return dict(self.competition)

    async def list_approved_roster(self) -> list[dict[str, Any]]:
        return [
            {"email": "s@example.com", "role": "student", "name": "Ada", "rank": None},
            {"email": "t@example.com", "role": "student", "name": "Bea", "rank": None},
        ]

    async def list_score_events_for_workspace(self, workspace_id: str) -> list[dict[str, Any]]:
        return list(self.events)

    async def list_score_events_for_user(self, workspace_id: str, user_id: str) -> list[dict[str, Any]]:
        return [row for row in self.events if row["user_id"] == user_id]

    async def list_progress_for_workspace(self, workspace_id: str) -> list[dict[str, Any]]:
        return list(self.progress)

    async def list_progress_for_user(self, workspace_id: str, user_id: str) -> list[dict[str, Any]]:
        return [row for row in self.progress if row["user_id"] == user_id]

    async def list_answers_for_workspace(self, workspace_id: str) -> list[dict[str, Any]]:
        return list(self.answers)

    async def list_answers_for_user(self, workspace_id: str, user_id: str) -> list[dict[str, Any]]:
        return [row for row in self.answers if row["user_id"] == user_id]


def test_points_after_the_end_stay_on_the_profile_and_off_the_frozen_board() -> None:
    atlas = _BoardAtlas()
    service = AtlasService(
        atlas=atlas,  # type: ignore[arg-type]
        assessments=_BoardQuizzes(),  # type: ignore[arg-type]
        sources=None,  # type: ignore[arg-type]
        lessons=None,  # type: ignore[arg-type]
        db=None,  # type: ignore[arg-type]
        settings=None,  # type: ignore[arg-type]
        clock=lambda: LATE_CLOCK,
    )

    async def auth_users() -> list[dict[str, Any]]:
        return [
            {"id": "student-1", "email": "s@example.com"},
            {"id": "student-2", "email": "t@example.com"},
        ]

    service._list_auth_users = auth_users  # type: ignore[method-assign]

    board = asyncio.run(service.leaderboard(user=STUDENT, workspace_id="ws-1"))
    profile = asyncio.run(
        service.me(user=STUDENT, workspace_id="ws-1", workspace_name="The Basic School")
    )
    personal = asyncio.run(
        service.me(user=STUDENT, workspace_id="ws-1", workspace_name="Personal notes")
    )

    by_id = {entry.user_id: entry for entry in board.entries}
    assert board.finalized is True
    assert by_id["student-1"].lifetime_ap == 10
    assert by_id["student-1"].concepts_mastered == 1
    assert by_id["student-1"].accuracy == 100
    assert by_id["student-2"].lifetime_ap == 20
    assert by_id["student-2"].rank < by_id["student-1"].rank
    assert profile.lifetime_ap == 65
    assert profile.concepts_mastered == 2
    assert profile.accuracy == 50
    assert profile.phase_i_rank == by_id["student-1"].rank
    assert personal.lifetime_ap == 65
    assert personal.phase_i_rank is None
