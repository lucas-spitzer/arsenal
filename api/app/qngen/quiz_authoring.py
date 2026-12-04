"""Admin edits to a published quiz.

Same field rules Forge uses while a knowledge project is still composing.
Library questions are already ready, so this path does not require a project.
"""

from __future__ import annotations

import random
import zlib
from typing import Any

from app.knowledge.answer_pool import (
    BLOOM_LEVELS,
    TRUE_FALSE,
    TRUE_FALSE_OPTIONS,
    AnswerPool,
    AnswerPoolError,
    Draw,
    draw,
    validate_pool,
)
from app.knowledge.cards import QUESTION_FORMATS, SHORT_ANSWER
from app.qngen.skills.shared.item_mapping import normalize_question_type
from app.repositories.assessments import AssessmentRepository

_DIFFICULTIES = frozenset({"easy", "medium", "hard"})


class QuizAuthoringError(ValueError):
    """The edit cannot be stored."""


class QuizNotFoundError(LookupError):
    """The quiz is missing, or it belongs to another workspace."""


def apply_question_save(payload: dict[str, Any]) -> dict[str, Any]:
    """Fields written onto a quiz row. Source, lesson, origin, and visual stay put."""
    item_format = str(payload.get("format") or "")
    if item_format not in QUESTION_FORMATS:
        raise QuizAuthoringError("Choose a question format.")
    bloom = payload.get("bloom_level") or None
    if bloom is not None and str(bloom) not in BLOOM_LEVELS:
        raise QuizAuthoringError("Choose a cognitive level.")
    difficulty = str(payload.get("difficulty") or "medium")
    if difficulty not in _DIFFICULTIES:
        raise QuizAuthoringError("Choose a difficulty.")
    changes = _question_changes(payload, item_format=item_format)
    changes["bloom_level"] = None if bloom is None else str(bloom)
    changes["difficulty"] = difficulty
    return changes


def _question_changes(payload: dict[str, Any], *, item_format: str) -> dict[str, Any]:
    question = " ".join(str(payload.get("question") or "").split())
    if not question:
        raise QuizAuthoringError("Write the question.")
    explanation = str(payload.get("explanation") or "").strip() or None
    if item_format == SHORT_ANSWER:
        criteria = [
            " ".join(str(item).split())
            for item in payload.get("evaluation_criteria") or []
            if str(item).strip()
        ]
        if not criteria:
            raise QuizAuthoringError("Add at least one criterion.")
        return {
            "question": question,
            "subtype": item_format,
            "question_type": normalize_question_type(item_format),
            "options": [],
            "correct_answer": "",
            "answer_pool": {},
            "evaluation_criteria": criteria,
            "explanation": explanation,
        }
    try:
        pool = AnswerPool.model_validate(payload.get("answer_pool") or {})
        pool.correct = [" ".join(text.split()) for text in pool.correct if text.strip()]
        for row in pool.distractors:
            row.text = " ".join(row.text.split())
        pool.distractors = [row for row in pool.distractors if row.text]
        validate_pool(pool, item_format)
        rendered = _default_render(question, pool, item_format)
    except AnswerPoolError as exc:
        raise QuizAuthoringError(str(exc)) from exc
    return {
        "question": rendered.question or question,
        "subtype": item_format,
        "question_type": normalize_question_type(item_format),
        "options": rendered.options,
        "correct_answer": rendered.correct_answer,
        "answer_pool": pool.model_dump(),
        "evaluation_criteria": [],
        "explanation": explanation,
    }


def _default_render(question: str, pool: AnswerPool, item_format: str) -> Draw:
    """One deterministic draw stored on the row for readers without pool support."""
    if item_format == TRUE_FALSE:
        if question in pool.correct:
            return Draw(question=question, options=list(TRUE_FALSE_OPTIONS), correct_answer="True")
        if any(row.text == question for row in pool.distractors):
            return Draw(question=question, options=list(TRUE_FALSE_OPTIONS), correct_answer="False")
        return draw(pool, item_format, random.Random(0))
    picked = draw(pool, item_format, random.Random(zlib.crc32(question.encode("utf-8"))))
    return Draw(options=picked.options, correct_answer=picked.correct_answer)


class QuizAuthoringService:
    def __init__(self, assessments: AssessmentRepository) -> None:
        self.assessments = assessments

    async def update_for_owner(
        self,
        quiz_id: str,
        owner_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        row = await self.assessments.get_quiz_for_owner(quiz_id, owner_id)
        if row is None:
            raise QuizNotFoundError("Quiz question not found.")
        changes = apply_question_save(payload)
        updated = await self.assessments.update_quiz(quiz_id, str(row["workspace_id"]), changes)
        if updated is None:
            raise QuizNotFoundError("Quiz question not found.")
        return updated

    async def delete_for_owner(self, quiz_id: str, owner_id: str) -> None:
        row = await self.assessments.get_quiz_for_owner(quiz_id, owner_id)
        if row is None:
            raise QuizNotFoundError("Quiz question not found.")
        await self.assessments.delete_quiz(quiz_id, str(row["workspace_id"]))
