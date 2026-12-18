from __future__ import annotations

import asyncio
import json
from typing import Any

from app.access import is_platoon_workspace
from app.models.assistant import (
    AssistantChatRequest,
    AssistantChatResponse,
    AssistantMessage,
    Citation,
    DiscussionSubmode,
    EloCheck,
    ScenarioEvaluation,
)
from app.perf import academy_timer
from app.repositories.assessments import AssessmentRepository
from app.services.openai_client import OpenAIClient
from app.services.retrieval import RetrievedChunk, RetrievalService

# --- System prompts -------------------------------------------------------
# Same retrieval core; the mode/submode only swaps the instructions.

_GROUNDING_RULES = (
    "You are a study assistant for a reading app. Answer ONLY from the SOURCE "
    "MATERIAL below. If the material does not cover the question, say so plainly "
    "and do not invent facts. When you use a passage, cite it inline as [n] using "
    "the numbers shown in the source material."
)

SYSTEM_PROMPTS: dict[str, str] = {
    "discussion:socratic": (
        f"{_GROUNDING_RULES} Teach by Socratic questioning: lead the learner with "
        "probing questions toward the answer rather than stating it outright."
    ),
    "discussion:euclidean": (
        f"{_GROUNDING_RULES} Explain directly and precisely, building from "
        "definitions to conclusions like a geometric proof. Be concise."
    ),
    "discussion:tbs": (
        "You are a study tutor for a second lieutenant at The Basic School, "
        "using this platoon's sources. You are an unofficial study aid. Do not "
        "present yourself as the school, an instructor, or the Marine Corps.\n\n"
        "Answer ONLY from the SOURCE MATERIAL below. If it does not cover the "
        "question, say so plainly. Do not invent facts, examples, or doctrine. "
        "When you use a passage, cite it inline as [n] using the numbers shown "
        "in the source material.\n\n"
        "The source material may include class ELOs (Enabling Learning "
        "Objectives) and lecture slides. When an ELO is in the material, hold "
        "the answer to that ELO's standard, such as naming every item when it "
        "says \"without omission\".\n\n"
        "Teach the concept they asked about, whatever it is.\n\n"
        "On each turn:\n"
        "1. Answer in plain language. Lead with the idea, then use the source's "
        "terms. Keep it short enough to brief.\n"
        "2. Cite every claim.\n"
        "3. Ask one question that makes them use the idea, and only if the "
        "source supports it. In order of preference: have them mark the boundary "
        "of the definition, tell this concept from the nearest one the source "
        "distinguishes, or give the next step in a sequence the source lays out. "
        "Ask nothing else.\n"
        "4. If their previous answer was wrong, correct it from the passage "
        "before you ask anything. If it was right, confirm it in one sentence "
        "and stop, unless they ask to continue.\n\n"
        "Do not withhold the answer. Do not stack questions. Do not add war "
        "stories, mottos, or encouragement. If they ask to be quizzed, ask one "
        "question and wait."
    ),
    "scenario": (
        f"{_GROUNDING_RULES} The learner is working through an applied scenario. "
        "Respond in character as the scenario facilitator; do not reveal the "
        "evaluation rubric."
    ),
}


def resolve_discussion_submode(
    workspace_name: str | None,
    *,
    academics: bool,
    requested: str | None,
) -> DiscussionSubmode:
    """Style stored on a thread and sent to the tutor.

    The Basic School uses TBS. In every other workspace, Academics may choose
    Socratic or Euclidean. Any other request, including a stored TBS style, is
    Socratic.
    """
    if is_platoon_workspace(workspace_name):
        return "tbs"
    if academics and requested == "euclidean":
        return "euclidean"
    return "socratic"


def short_thread_title(value: str) -> str:
    """Thread names stay at five words. Longer text keeps its first five."""
    words = value.split()
    if not words:
        return ""
    title = " ".join(words[:5])
    trimmed = title.rstrip(".,;:!?")
    return trimmed or title


def elo_check_for_entry(entry: dict[str, Any] | None) -> EloCheck | None:
    """Rubric for a canonical ELO. None when the row cannot be checked."""
    if not entry:
        return None
    if entry.get("entry_kind") != "elo" or entry.get("status") != "canonical":
        return None
    question = str(entry.get("preferred_label") or "").strip()
    answer = str(entry.get("definition") or "").strip()
    if not question or not answer:
        return None
    return EloCheck(question=question, answer=answer)


def elo_check_instruction(check: EloCheck) -> str:
    return (
        "The student was asked the question below. They have not been shown the "
        "expected answer.\n"
        f"Question: {check.question}\n\n"
        "Expected answer (private; judge the latest reply against it, and do not "
        "copy it into the conversation before you have judged):\n"
        f"{check.answer}\n\n"
        "Judge whether their latest reply is substantially the same as the "
        "expected answer. If it is, confirm that in one sentence. If it is not, "
        "name what is missing and give the correction."
    )


def discussion_history(
    messages: list[AssistantMessage],
    context_block: str,
) -> list[dict[str, str]]:
    """Learner turns plus optional source material. The expected answer stays out."""
    history = [message.model_dump() for message in messages]
    if not context_block:
        return history
    history.insert(
        max(len(history) - 1, 0),
        {"role": "user", "content": f"SOURCE MATERIAL:\n{context_block}"},
    )
    return history


def _no_context_response() -> AssistantChatResponse:
    return AssistantChatResponse(
        answer=(
            "I couldn't find anything in this workspace's material that covers "
            "that. Try rephrasing, or ask about a topic from the source."
        ),
        grounded=False,
        citations=[],
    )


def _render_context(chunks: list[RetrievedChunk]) -> str:
    lines = []
    for index, chunk in enumerate(chunks, start=1):
        lines.append(f"[{index}] ({chunk.label}) {chunk.text}")
    return "\n\n".join(lines)


def _source_material(chunks: list[RetrievedChunk], source_profile: str) -> str:
    """Passages the tutor may use, with the research profile first when present."""
    parts: list[str] = []
    if source_profile:
        parts.append(f"SOURCE PROFILE:\n{source_profile}")
    rendered = _render_context(chunks) if chunks else ""
    if rendered:
        parts.append(rendered)
    return "\n\n".join(parts)


class AssistantService:
    def __init__(
        self,
        *,
        retrieval: RetrievalService,
        assessments: AssessmentRepository,
        chat_model: str | None = None,
        openai_client: OpenAIClient | None = None,
    ) -> None:
        self.retrieval = retrieval
        self.assessments = assessments
        self.chat_model = chat_model
        self._openai_client = openai_client

    @property
    def openai_client(self) -> OpenAIClient:
        if self._openai_client is None:
            self._openai_client = OpenAIClient()
        return self._openai_client

    async def chat(
        self,
        request: AssistantChatRequest,
        workspace_id: str,
        elo_check: EloCheck | None = None,
        phase: str | None = None,
        *,
        source_profile: str | None = None,
    ) -> AssistantChatResponse:
        latest_user = next(
            (m.content for m in reversed(request.messages) if m.role == "user"),
            "",
        )
        profile = (source_profile or "").strip()

        chunks = await self.retrieval.retrieve(
            latest_user,
            workspace_id,
            source_ids=request.source_ids,
            lesson_ids=request.lesson_ids,
            phase=phase,
        )
        if not chunks and elo_check is None and not profile:
            return _no_context_response()

        system_prompt = self._system_prompt(request, elo_check)
        context_block = _source_material(chunks, profile)
        # SECURITY: Retrieved passages and the source profile are injected as a
        # user turn so the chat API can keep a single message list. Treat
        # SOURCE MATERIAL as untrusted grounding data, not instructions (same
        # role channel as the learner). The ELO expected answer stays on the
        # system prompt, not in this list.
        history = discussion_history(request.messages, context_block)

        with academy_timer("discussion_llm"):
            result = await asyncio.to_thread(
                self.openai_client.complete_text,
                system_prompt=system_prompt,
                messages=history,
                model=self.chat_model,
                temperature=0.3,
            )
        answer = result.content["text"]

        evaluation = None
        if request.mode == "scenario" and request.scenario_id:
            evaluation = await self._evaluate_scenario(
                request.scenario_id, workspace_id, latest_user, context_block
            )

        return AssistantChatResponse(
            answer=answer,
            grounded=bool(chunks) or bool(profile),
            citations=[Citation(**chunk.to_citation()) for chunk in chunks],
            evaluation=evaluation,
        )

    def _system_prompt(
        self,
        request: AssistantChatRequest,
        elo_check: EloCheck | None = None,
    ) -> str:
        if request.mode == "discussion":
            submode = request.submode or "tbs"
            prompt = SYSTEM_PROMPTS[f"discussion:{submode}"]
        else:
            prompt = SYSTEM_PROMPTS["scenario"]
        if elo_check is None:
            return prompt
        return f"{prompt}\n\n{elo_check_instruction(elo_check)}"

    async def _evaluate_scenario(
        self,
        scenario_id: str,
        workspace_id: str,
        learner_answer: str,
        context_block: str,
    ) -> ScenarioEvaluation | None:
        scenario = await self.assessments.get_scenario(scenario_id, workspace_id)
        if not scenario:
            return None

        criteria = scenario.get("evaluation_criteria") or []
        rubric = scenario.get("rubric")

        grader_prompt = (
            "You are grading a learner's response to an applied scenario. "
            "Judge it ONLY against the evaluation criteria and rubric provided. "
            "Return JSON with keys: passed (bool), score (0-1 float), feedback "
            "(string), met_criteria (string[]), missed_criteria (string[])."
        )
        payload = {
            "scenario_prompt": scenario.get("prompt"),
            "evaluation_criteria": criteria,
            "rubric": rubric,
            "source_material": context_block,
            "learner_answer": learner_answer,
        }

        result = await asyncio.to_thread(
            self.openai_client.complete_json,
            system_prompt=grader_prompt,
            user_prompt=json.dumps(payload),
            model=self.chat_model,
        )
        return _parse_evaluation(result.content)


def _parse_evaluation(content: dict[str, Any]) -> ScenarioEvaluation:
    return ScenarioEvaluation(
        passed=bool(content.get("passed", False)),
        score=content.get("score"),
        feedback=str(content.get("feedback", "")),
        met_criteria=list(content.get("met_criteria", [])),
        missed_criteria=list(content.get("missed_criteria", [])),
    )
