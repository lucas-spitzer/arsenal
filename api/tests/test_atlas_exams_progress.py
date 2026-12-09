import random

from app.services.atlas_exams import (
    assemble_full_practice,
    assemble_subject_exam,
    progress_bucket,
    selection_mix,
)


def _quiz(quiz_id: str, *, source_id: str | None = None, lesson_id: str | None = None) -> dict:
    return {
        "id": quiz_id,
        "source_id": source_id,
        "lesson_id": lesson_id,
        "question": f"Question {quiz_id}?",
        "question_type": "multiple_choice",
        "subtype": "multiple_choice",
        "options": ["A", "B", "C", "D"],
        "correct_answer": "A",
        "answer_pool": {
            "correct": ["A"],
            "distractors": [
                {"text": "B", "misconception": ""},
                {"text": "C", "misconception": ""},
                {"text": "D", "misconception": ""},
            ],
            "show_count": 4,
        },
    }


def _progress(*, correct: int = 0, incorrect: int = 0, mastered: bool = False) -> dict:
    return {
        "correct_count": correct,
        "incorrect_count": incorrect,
        "mastered_at": "2026-01-01T00:00:00+00:00" if mastered else None,
    }


def test_progress_bucket_keeps_mastery_after_a_miss() -> None:
    assert progress_bucket(None) == "unseen"
    assert progress_bucket(_progress()) == "unseen"
    assert progress_bucket(_progress(incorrect=2)) == "weak"
    assert progress_bucket(_progress(correct=2)) == "learning"
    assert progress_bucket(_progress(correct=5, incorrect=3, mastered=True)) == "mastered"


def test_subject_exam_reserves_unseen_and_weak_floors() -> None:
    quizzes = [
        *[_quiz(f"u-{index}", source_id="src-1") for index in range(2)],
        _quiz("w-0", source_id="src-1"),
        *[_quiz(f"l-{index}", source_id="src-1") for index in range(10)],
    ]
    progress = {"w-0": _progress(incorrect=2)}
    progress.update({f"l-{index}": _progress(correct=1) for index in range(10)})
    for seed in range(5):
        shown, snapshot = assemble_subject_exam(
            quizzes,
            subject_kind="source",
            subject_id="src-1",
            subject_name="Demo",
            rng=random.Random(seed),
            progress_by_quiz=progress,
        )
        shown_ids = {row["quiz_id"] for row in shown}
        assert {"u-0", "u-1", "w-0"} <= shown_ids
        assert snapshot["selection_mix"] == {"unseen": 2, "weak": 1, "learning": 7, "mastered": 0}


def test_subject_exam_caps_mastered_when_other_questions_remain() -> None:
    quizzes = [
        *[_quiz(f"u-{index}", source_id="src-1") for index in range(4)],
        *[_quiz(f"w-{index}", source_id="src-1") for index in range(2)],
        *[_quiz(f"l-{index}", source_id="src-1") for index in range(2)],
        *[_quiz(f"m-{index}", source_id="src-1") for index in range(12)],
    ]
    progress = {f"w-{index}": _progress(incorrect=1) for index in range(2)}
    progress.update({f"l-{index}": _progress(correct=1) for index in range(2)})
    progress.update({f"m-{index}": _progress(correct=5, incorrect=5, mastered=True) for index in range(12)})
    for seed in range(5):
        _, snapshot = assemble_subject_exam(
            quizzes,
            subject_kind="source",
            subject_id="src-1",
            subject_name="Demo",
            rng=random.Random(seed),
            progress_by_quiz=progress,
        )
        assert snapshot["selection_mix"] == {"unseen": 4, "weak": 2, "learning": 2, "mastered": 2}


def test_mastered_miss_does_not_fill_the_weak_floor() -> None:
    quizzes = [
        *[_quiz(f"u-{index}", source_id="src-1") for index in range(2)],
        *[_quiz(f"m-{index}", source_id="src-1") for index in range(10)],
    ]
    progress = {f"m-{index}": _progress(correct=5, incorrect=4, mastered=True) for index in range(10)}
    _, snapshot = assemble_subject_exam(
        quizzes,
        subject_kind="source",
        subject_id="src-1",
        subject_name="Demo",
        rng=random.Random(1),
        progress_by_quiz=progress,
    )
    assert snapshot["selection_mix"] == {"unseen": 2, "weak": 0, "learning": 0, "mastered": 8}


def test_empty_progress_treats_every_question_as_unseen() -> None:
    quizzes = [_quiz(f"q-{index}", source_id="src-1") for index in range(12)]
    shown, snapshot = assemble_subject_exam(
        quizzes,
        subject_kind="source",
        subject_id="src-1",
        subject_name="Demo",
        rng=random.Random(3),
    )
    assert len({row["quiz_id"] for row in shown}) == 10
    assert snapshot["selection_mix"] == {"unseen": 10, "weak": 0, "learning": 0, "mastered": 0}


FULL_SOURCES = [
    {"id": "src-1-4", "filename": "MCDP 1-4.pdf", "source_metadata": {}},
    {"id": "src-1-1", "filename": "MCDP 1-1.pdf", "source_metadata": {}},
    {"id": "src-wf", "filename": "MCDP 1 Warfighting.pdf", "source_metadata": {}},
    {"id": "src-afo", "filename": "Armed Forces Officer.pdf", "source_metadata": {}},
    {"id": "src-ops", "filename": "Ops.pdf", "source_metadata": {"display_name": "Operations"}},
]
FULL_LESSONS = [
    {"id": "les-nav", "title": "Land Navigation"},
    {"id": "les-uni", "title": "Uniforms, Customs, and Courtesies"},
    {"id": "les-tccc", "title": "Tactical Combat Casualty Care"},
    {"id": "les-comm", "title": "Communications Equipment"},
    {"id": "les-empty", "title": "Cardinal Virtues"},
]


def _full_quizzes(*, uniforms: int = 12) -> list[dict]:
    return [
        *[_quiz(f"wf-{index}", source_id="src-wf") for index in range(35)],
        *[_quiz(f"m14-{index}", source_id="src-1-4") for index in range(3)],
        *[_quiz(f"nav-{index}", lesson_id="les-nav") for index in range(20)],
        *[_quiz(f"afo-{index}", source_id="src-afo") for index in range(12)],
        *[_quiz(f"ops-{index}", source_id="src-ops") for index in range(12)],
        *[_quiz(f"uni-{index}", lesson_id="les-uni") for index in range(uniforms)],
        *[_quiz(f"tccc-{index}", lesson_id="les-tccc") for index in range(2)],
        *[_quiz(f"comm-{index}", lesson_id="les-comm") for index in range(1)],
    ]


def _ids(shown: list[dict], prefix: str) -> list[str]:
    return [row["quiz_id"] for row in shown if row["quiz_id"].startswith(prefix)]


def test_full_practice_without_progress_keeps_quotas_and_is_all_unseen() -> None:
    shown, snapshot = assemble_full_practice(
        _full_quizzes(),
        FULL_SOURCES,
        FULL_LESSONS,
        rng=random.Random(7),
    )
    ids = [row["quiz_id"] for row in shown]
    assert len(ids) == 30
    assert len(set(ids)) == 30
    assert snapshot["quotas"] == {"warfighting": 10, "land_navigation": 5, "other": 15}
    assert len(_ids(shown, "wf-")) == 10
    assert len(_ids(shown, "nav-")) == 5
    assert len(_ids(shown, "tccc-")) >= 1
    assert len(_ids(shown, "comm-")) == 1
    assert snapshot["selection_mix"] == {"unseen": 30, "weak": 0, "learning": 0, "mastered": 0}


def _studied_progress() -> dict[str, dict]:
    progress: dict[str, dict] = {}
    for index in range(3):
        progress[f"wf-{index}"] = _progress(incorrect=2)
        progress[f"uni-{index}"] = _progress(incorrect=2)
    for index in range(3, 11):
        progress[f"wf-{index}"] = _progress(correct=5, mastered=True)
        progress[f"uni-{index}"] = _progress(correct=5, incorrect=1, mastered=True)
    for index in range(11, 16):
        progress[f"wf-{index}"] = _progress(correct=1)
    for index in range(11, 13):
        progress[f"uni-{index}"] = _progress(correct=2)
    for index in range(2):
        progress[f"nav-{index}"] = _progress(incorrect=2)
    for index in range(2, 9):
        progress[f"nav-{index}"] = _progress(correct=5, mastered=True)
    for index in range(9, 11):
        progress[f"nav-{index}"] = _progress(correct=1)
    progress["tccc-0"] = _progress(incorrect=1)
    return progress


def test_full_practice_applies_floors_inside_each_quota() -> None:
    progress = _studied_progress()
    quizzes = _full_quizzes(uniforms=20)
    for seed in range(5):
        shown, snapshot = assemble_full_practice(
            quizzes,
            FULL_SOURCES,
            FULL_LESSONS,
            rng=random.Random(seed),
            progress_by_quiz=progress,
        )
        ids = [row["quiz_id"] for row in shown]
        assert len(set(ids)) == 30
        warfighting = selection_mix(_ids(shown, "wf-"), progress)
        land_nav = selection_mix(_ids(shown, "nav-"), progress)
        other_ids = [*_ids(shown, "uni-"), *_ids(shown, "tccc-"), *_ids(shown, "comm-")]
        other = selection_mix(other_ids, progress)
        assert sum(warfighting.values()) == 10
        assert sum(land_nav.values()) == 5
        assert sum(other.values()) == 15
        assert warfighting["unseen"] >= 2
        assert warfighting["weak"] >= 1
        assert warfighting["mastered"] <= 2
        assert land_nav["unseen"] >= 1
        assert land_nav["weak"] >= 1
        assert land_nav["mastered"] <= 1
        assert other["unseen"] >= 3
        assert other["weak"] >= 2
        assert other["mastered"] <= 3
        assert len(_ids(shown, "tccc-")) >= 1
        assert len(_ids(shown, "comm-")) == 1
        assert snapshot["selection_mix"] == selection_mix(ids, progress)
