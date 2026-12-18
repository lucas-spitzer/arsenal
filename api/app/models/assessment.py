from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.knowledge import AnswerPoolPayload, AssessmentVisualResponse


class AssessmentVisualSignRequest(BaseModel):
    flashcard_ids: list[str] = Field(default_factory=list, max_length=400)
    quiz_ids: list[str] = Field(default_factory=list, max_length=400)
    scenario_ids: list[str] = Field(default_factory=list, max_length=400)


class SignedAssessmentVisual(BaseModel):
    id: str
    url: str


class AssessmentVisualSignResponse(BaseModel):
    visuals: list[SignedAssessmentVisual]


class FlashcardResponse(BaseModel):
    id: str
    workspace_id: str
    source_id: str | None
    knowledge_project_id: str | None = None
    production_run_id: str | None
    stage_run_id: str | None
    item_id: str | None = None
    subtype: str | None = None
    front: str
    back: str
    difficulty: str
    tags: list[str]
    citations: list[dict[str, Any]]
    origin: dict[str, Any]
    visual: AssessmentVisualResponse | None = None
    created_at: datetime


class QuizResponse(BaseModel):
    id: str
    workspace_id: str
    source_id: str | None
    lesson_id: str | None = None
    knowledge_project_id: str | None = None
    production_run_id: str | None
    stage_run_id: str | None
    item_id: str | None = None
    subtype: str | None = None
    question: str
    question_type: str
    options: list[Any]
    correct_answer: str
    answer_pool: dict[str, Any] = Field(default_factory=dict)
    evaluation_criteria: list[Any] = Field(default_factory=list)
    bloom_level: str | None = None
    explanation: str | None
    difficulty: str
    citations: list[dict[str, Any]]
    origin: dict[str, Any]
    visual: AssessmentVisualResponse | None = None
    created_at: datetime


class QuizUpdate(BaseModel):
    question: str
    format: str
    answer_pool: AnswerPoolPayload | None = None
    evaluation_criteria: list[str] = Field(default_factory=list)
    explanation: str | None = None
    difficulty: str = "medium"
    bloom_level: str | None = None


class ScenarioResponse(BaseModel):
    id: str
    workspace_id: str
    source_id: str | None
    knowledge_project_id: str | None = None
    production_run_id: str | None
    stage_run_id: str | None
    item_id: str | None = None
    subtype: str | None = None
    title: str
    prompt: str
    context: str | None
    evaluation_criteria: list[Any]
    rubric: dict[str, Any] | None = None
    bloom_level: str | None = None
    difficulty: str
    citations: list[dict[str, Any]]
    origin: dict[str, Any]
    visual: AssessmentVisualResponse | None = None
    created_at: datetime


def redact_quiz_key(quiz: QuizResponse) -> QuizResponse:
    """Drop the answer key. The stem and the shown options stay."""
    return quiz.model_copy(
        update={"correct_answer": "", "answer_pool": {}, "evaluation_criteria": []}
    )


def redact_scenario_key(scenario: ScenarioResponse) -> ScenarioResponse:
    """Drop the grading key. The prompt stays."""
    return scenario.model_copy(update={"evaluation_criteria": [], "rubric": None})
