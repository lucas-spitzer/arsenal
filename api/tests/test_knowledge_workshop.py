from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from app.config import get_settings
from app.knowledge.plans import flashcard_enabled_by_default, study_wiki_ids, visual_updates_for_rows
from app.pipeline import build_knowledge_draft_pipeline
from app.services.knowledge_projects import KnowledgeProjectError, KnowledgeProjectService
from app.worker.knowledge_runner import KnowledgeRunner


def test_flashcard_defaults_follow_kind_and_importance() -> None:
    assert flashcard_enabled_by_default({"entry_kind": "term", "importance": "essential"})
    assert flashcard_enabled_by_default({"entry_kind": "list", "importance": "supporting"})
    assert flashcard_enabled_by_default({"entry_kind": "compare", "importance": "supporting"})
    assert not flashcard_enabled_by_default({"entry_kind": "insight", "importance": "essential"})
    assert flashcard_enabled_by_default({"entry_kind": "term", "importance": "contextual"})
    assert flashcard_enabled_by_default({"entry_kind": "list", "importance": "contextual"})


def test_checked_list_pulls_component_terms_into_the_draft() -> None:
    plans = [
        {"item_type": "flashcard", "wiki_entry_id": "list-1", "enabled": True},
        {"item_type": "flashcard", "wiki_entry_id": "term-friction", "enabled": False},
        {"item_type": "flashcard", "wiki_entry_id": "term-other", "enabled": False},
    ]
    entries = [
        {
            "id": "list-1",
            "entry_kind": "list",
            "preferred_label": "Forms of Friction",
            "items": [{"name": "Friction", "details": "Resistance."}],
        },
        {"id": "term-friction", "entry_kind": "term", "preferred_label": "Friction", "items": []},
        {"id": "term-other", "entry_kind": "term", "preferred_label": "Tempo", "items": []},
    ]

    assert study_wiki_ids(plans, entries) == {"list-1", "term-friction"}


def test_checked_compare_pulls_pole_terms_into_the_draft() -> None:
    plans = [
        {"item_type": "flashcard", "wiki_entry_id": "compare-1", "enabled": True},
        {"item_type": "flashcard", "wiki_entry_id": "term-offense", "enabled": False},
        {"item_type": "flashcard", "wiki_entry_id": "term-other", "enabled": False},
    ]
    entries = [
        {
            "id": "compare-1",
            "entry_kind": "compare",
            "preferred_label": "Offense vs Defense",
            "aliases": ["Offense", "Defense"],
            "items": [{"name": "Initiative", "a": "Seizes it.", "b": "Yields it."}],
        },
        {"id": "term-offense", "entry_kind": "term", "preferred_label": "Offense", "items": []},
        {"id": "term-other", "entry_kind": "term", "preferred_label": "Tempo", "items": []},
    ]

    assert study_wiki_ids(plans, entries) == {"compare-1", "term-offense"}


def test_draft_pipeline_includes_only_requested_stages() -> None:
    steps = [step["step"] for step in build_knowledge_draft_pipeline(flashcards=True, questions=False, scenarios=True)]

    assert steps == ["generate-flashcards", "generate-scenarios", "attach-visuals"]


def test_visual_updates_skip_plans_without_a_file() -> None:
    plans = [
        {
            "id": "plan-with-file",
            "item_type": "flashcard",
            "wiki_entry_id": "wiki-1",
            "visual": {"storage_path": "ws/knowledge/p/visuals/plan-with-file/map.png", "kind": "diagram"},
        },
        {
            "id": "plan-empty",
            "item_type": "flashcard",
            "wiki_entry_id": "wiki-2",
            "visual": None,
        },
    ]
    rows = [
        {"id": "card-1", "citations": [{"uri": "wiki://wiki-1"}]},
        {"id": "card-2", "citations": [{"uri": "wiki://wiki-2"}]},
    ]

    updates = visual_updates_for_rows(plans, rows, item_type="flashcard")

    assert [update[0] for update in updates] == ["card-1"]


class _MemoryDb:
    def __init__(self) -> None:
        self.runs: dict[str, dict[str, Any]] = {}
        self.projects: dict[str, dict[str, Any]] = {}
        self.plans: list[dict[str, Any]] = []
        self.assessments: dict[str, list[dict[str, Any]]] = {"flashcards": [], "quizzes": [], "scenarios": []}
        self.deleted_projects: list[str] = []
        self.deleted_plan_types: list[list[str]] = []
        self.cleared: list[str] = []

    def get_wiki_entries(self, wiki_entry_ids: list[str]) -> list[dict[str, Any]]:
        return []

    def get_production_run(self, production_run_id: str) -> dict[str, Any] | None:
        return self.runs.get(production_run_id)

    def update_production_run(self, production_run_id: str, changes: dict[str, Any]) -> None:
        self.runs[production_run_id].update(changes)

    def sum_stage_run_costs(self, production_run_id: str) -> float:
        return 0.0

    def get_knowledge_project_for_run(self, production_run_id: str, column: str) -> dict[str, Any] | None:
        for project in self.projects.values():
            if project.get(column) == production_run_id:
                return project
        return None

    def update_knowledge_project(self, project_id: str, changes: dict[str, Any]) -> None:
        self.projects[project_id].update(changes)

    def get_sources(self, source_ids: list[str]) -> list[dict[str, Any]]:
        return [{"id": source_id, "title": "Book"} for source_id in source_ids]

    def list_knowledge_item_plans(self, project_id: str) -> list[dict[str, Any]]:
        return [plan for plan in self.plans if plan["knowledge_project_id"] == project_id]

    def delete_assessments_for_project(
        self,
        project_id: str,
        *,
        keep_flashcard_ids: set[str] | None = None,
    ) -> None:
        self.deleted_projects.append(project_id)
        keep = keep_flashcard_ids or set()
        self.assessments["flashcards"] = [
            row
            for row in self.assessments["flashcards"]
            if row.get("knowledge_project_id") == project_id and row["id"] in keep
        ]
        self.assessments["quizzes"] = []
        self.assessments["scenarios"] = []

    def delete_knowledge_item_plans(self, project_id: str, item_types: list[str]) -> None:
        self.deleted_plan_types.append(item_types)
        self.plans = [
            plan
            for plan in self.plans
            if plan["knowledge_project_id"] != project_id or plan["item_type"] not in item_types
        ]

    def clear_plan_assessments(
        self,
        project_id: str,
        item_type: str,
        *,
        keep_assessment_ids: set[str] | None = None,
    ) -> None:
        self.cleared.append(item_type)
        keep = keep_assessment_ids or set()
        for plan in self.plans:
            if plan["knowledge_project_id"] != project_id or plan["item_type"] != item_type:
                continue
            if str(plan.get("assessment_id") or "") in keep:
                continue
            plan["assessment_id"] = None

    def list_assessments_for_project(self, table: str, project_id: str) -> list[dict[str, Any]]:
        return [row for row in self.assessments[table] if row.get("knowledge_project_id") == project_id]

    def update_knowledge_item_plan(self, plan_id: str, changes: dict[str, Any]) -> None:
        for plan in self.plans:
            if plan["id"] == plan_id:
                plan.update(changes)

    def update_assessment(self, table: str, assessment_id: str, changes: dict[str, Any]) -> None:
        for row in self.assessments[table]:
            if row["id"] == assessment_id:
                row.update(changes)

    def insert_knowledge_item_plans(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        self.plans.extend(rows)
        return rows

    def insert_flashcards(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        saved = [{**row, "id": f"card-{len(self.assessments['flashcards']) + index}"} for index, row in enumerate(rows, start=1)]
        self.assessments["flashcards"].extend(saved)
        return saved


class _Stage:
    def __init__(self, db: _MemoryDb, *, table: str | None = None, row: dict[str, Any] | None = None) -> None:
        self.db = db
        self.table = table
        self.row = row
        self.calls: list[dict[str, Any]] = []

    def run_for_source(self, **kwargs: Any) -> str:
        self.calls.append(kwargs)
        if self.table and self.row:
            self.db.assessments[self.table].append(dict(self.row))
        return "stage-run"


def test_draft_replaces_project_items_and_scopes_enabled_entries() -> None:
    db = _MemoryDb()
    db.runs["run-1"] = {
        "id": "run-1",
        "pipeline": build_knowledge_draft_pipeline(flashcards=True, questions=False, scenarios=False),
    }
    db.projects["project-1"] = {
        "id": "project-1",
        "workspace_id": "ws-1",
        "source_id": "source-1",
        "draft_run_id": "run-1",
        "draft_questions": False,
        "draft_scenarios": False,
    }
    db.plans = [
        {
            "id": "plan-on",
            "knowledge_project_id": "project-1",
            "wiki_entry_id": "wiki-on",
            "item_type": "flashcard",
            "enabled": True,
            "assessment_id": "old-card",
            "visual": {"storage_path": "ws/knowledge/project-1/visuals/plan-on/icon.png", "kind": "icon", "placement": "back"},
        },
        {
            "id": "plan-off",
            "knowledge_project_id": "project-1",
            "wiki_entry_id": "wiki-off",
            "item_type": "flashcard",
            "enabled": False,
            "visual": None,
        },
        {
            "id": "plan-question",
            "knowledge_project_id": "project-1",
            "wiki_entry_id": None,
            "item_type": "question",
            "enabled": True,
            "assessment_id": "old-quiz",
            "visual": None,
        },
    ]
    db.assessments["flashcards"] = [{"id": "old-card", "knowledge_project_id": "project-1"}]
    flashcards = _Stage(
        db,
        table="flashcards",
        row={
            "id": "new-card",
            "knowledge_project_id": "project-1",
            "citations": [{"uri": "wiki://wiki-on"}],
        },
    )
    questions = _Stage(db)
    runner = KnowledgeRunner(db=db, flashcards=flashcards, questions=questions, scenarios=_Stage(db))

    result = runner.draft("run-1")

    assert result["status"] == "completed"
    assert db.deleted_projects == ["project-1"]
    assert db.deleted_plan_types == [["question", "scenario"]]
    assert db.cleared == ["flashcard"]
    assert flashcards.calls[0]["wiki_ids"] == {"wiki-on"}
    assert flashcards.calls[0]["skip_importance_filter"] is True
    assert questions.calls == []
    linked = next(plan for plan in db.plans if plan["id"] == "plan-on")
    assert linked["assessment_id"] == "new-card"
    attached = next(row for row in db.assessments["flashcards"] if row["id"] == "new-card")
    assert attached["visual"]["storage_path"].endswith("icon.png")
    assert db.projects["project-1"]["status"] == "ready"
    assert not any(plan["item_type"] == "question" for plan in db.plans)


def test_draft_keeps_definition_cards() -> None:
    db = _MemoryDb()
    db.runs["run-1"] = {
        "id": "run-1",
        "pipeline": build_knowledge_draft_pipeline(flashcards=True, questions=True, scenarios=False),
    }
    db.projects["project-1"] = {
        "id": "project-1",
        "workspace_id": "ws-1",
        "source_id": "source-1",
        "draft_run_id": "run-1",
        "draft_questions": True,
        "draft_scenarios": False,
    }
    db.plans = [
        {
            "id": "plan-term",
            "knowledge_project_id": "project-1",
            "wiki_entry_id": "wiki-term",
            "item_type": "flashcard",
            "enabled": True,
            "assessment_id": "kept-card",
            "visual": None,
        },
    ]
    db.assessments["flashcards"] = [
        {
            "id": "kept-card",
            "knowledge_project_id": "project-1",
            "citations": [{"uri": "wiki://wiki-term"}],
            "origin": {"source": "wiki_definition"},
            "front": "Friction",
            "back": "Resistance in war.",
        },
    ]
    flashcards = _Stage(db)
    questions = _Stage(db, table="quizzes", row={"id": "quiz-1", "knowledge_project_id": "project-1"})
    runner = KnowledgeRunner(db=db, flashcards=flashcards, questions=questions, scenarios=_Stage(db))

    runner.draft("run-1")

    assert flashcards.calls == []
    assert questions.calls[0]["wiki_ids"] == {"wiki-term"}
    assert questions.calls[0]["items_per_concept"] == 3
    kept = db.assessments["flashcards"][0]
    assert kept["id"] == "kept-card"
    assert kept["back"] == "Resistance in war."
    linked = next(plan for plan in db.plans if plan["id"] == "plan-term")
    assert linked["assessment_id"] == "kept-card"


def test_definition_cards_are_written_for_terms_lists_and_abbreviations() -> None:
    from app.knowledge.cards import definition_card_back, flashcard_sides

    assert definition_card_back(
        {"entry_kind": "term", "definition": "Resistance in war.", "significance": "Leave this off."},
    ) == "Resistance in war."
    assert definition_card_back(
        {
            "entry_kind": "list",
            "definition": "The forms.",
            "items": [
                {"name": "Friction", "details": "Resistance."},
                {"name": "Chance"},
            ],
        },
    ) == "1. Friction\n2. Chance"
    assert definition_card_back(
        {
            "entry_kind": "abbreviation",
            "preferred_label": "METT-T",
            "significance": "Mission, Enemy, Terrain and Weather, Troops and Support Available, Time Available",
            "definition": "A planning framework.",
        },
    ) == (
        "Mission, Enemy, Terrain and Weather, Troops and Support Available, Time Available\n"
        "A planning framework."
    )
    assert definition_card_back(
        {
            "entry_kind": "compare",
            "preferred_label": "Offense vs Defense",
            "aliases": ["Offense", "Defense"],
            "definition": "Two forms of combat.",
            "items": [
                {"name": "Initiative", "a": "Seizes it.", "b": "Yields it."},
            ],
        },
    ) == "Initiative — Offense: Seizes it. · Defense: Yields it."
    listed = {
        "entry_kind": "list",
        "preferred_label": "Forms",
        "definition": "The forms.",
        "items": [{"name": "Friction", "details": "Resistance."}, {"name": "Chance"}],
    }
    assert flashcard_sides(listed, "label_description") == ("Forms", "1. Friction\n2. Chance")

    db = _MemoryDb()
    project = {"id": "project-1", "workspace_id": "ws-1", "source_id": "source-1"}
    db.plans = [
        {"id": "plan-term", "item_type": "flashcard", "wiki_entry_id": "wiki-term"},
        {"id": "plan-list", "item_type": "flashcard", "wiki_entry_id": "wiki-list"},
        {"id": "plan-abbr", "item_type": "flashcard", "wiki_entry_id": "wiki-abbr"},
        {"id": "plan-compare", "item_type": "flashcard", "wiki_entry_id": "wiki-compare"},
        {"id": "plan-insight", "item_type": "flashcard", "wiki_entry_id": "wiki-insight"},
    ]
    entries = [
        {"id": "wiki-term", "entry_kind": "term", "preferred_label": "Friction", "definition": "Resistance.", "importance": "contextual"},
        {
            "id": "wiki-list",
            "entry_kind": "list",
            "preferred_label": "Forms",
            "definition": "The forms.",
            "items": [{"name": "Friction", "details": "Resistance."}],
        },
        {
            "id": "wiki-abbr",
            "entry_kind": "abbreviation",
            "preferred_label": "METT-T",
            "significance": "Mission Enemy Terrain Troops Time",
            "definition": "A planning framework.",
        },
        {
            "id": "wiki-compare",
            "entry_kind": "compare",
            "preferred_label": "Offense vs Defense",
            "aliases": ["Offense", "Defense"],
            "definition": "Two forms.",
            "items": [{"name": "Initiative", "a": "Seizes it.", "b": "Yields it."}],
        },
        {"id": "wiki-insight", "entry_kind": "insight", "preferred_label": "Aside", "definition": "Not a card."},
    ]
    KnowledgeRunner(db=db)._write_definition_flashcards(project, db.plans, entries)

    assert [row["front"] for row in db.assessments["flashcards"]] == [
        "Friction",
        "Forms",
        "METT-T",
        "Offense vs Defense",
    ]
    assert db.assessments["flashcards"][1]["back"] == "1. Friction"
    assert db.assessments["flashcards"][2]["back"] == "Mission Enemy Terrain Troops Time\nA planning framework."
    assert db.assessments["flashcards"][3]["back"] == "Initiative — Offense: Seizes it. · Defense: Yields it."
    assert all(row["origin"]["source"] == "wiki_definition" for row in db.assessments["flashcards"])
    linked = {plan["id"]: plan.get("assessment_id") for plan in db.plans}
    assert linked["plan-term"]
    assert linked["plan-list"]
    assert linked["plan-abbr"]
    assert linked["plan-compare"]
    assert linked["plan-insight"] is None


def test_delete_composing_project_removes_its_cards() -> None:
    service = KnowledgeProjectService.__new__(KnowledgeProjectService)
    removed: list[tuple[str, object]] = []

    class Projects:
        async def list_assessments(self, table: str, project_id: str) -> list[dict[str, Any]]:
            assert project_id == "project-1"
            if table == "flashcards":
                return [{"id": "card-1"}]
            return []

        async def delete_rows(self, table: str, row_ids: list[str]) -> None:
            removed.append((table, row_ids))

        async def delete(self, project_id: str) -> None:
            removed.append(("project", project_id))

    service.projects = Projects()
    asyncio.run(service.delete_project({"id": "project-1", "status": "composing"}))

    assert ("flashcards", ["card-1"]) in removed
    assert ("project", "project-1") in removed


def test_delete_entry_removes_its_card_and_leaves_the_others() -> None:
    service = KnowledgeProjectService.__new__(KnowledgeProjectService)
    removed: list[tuple[str, list[str]]] = []
    plans = [
        {
            "id": "plan-keep",
            "item_type": "flashcard",
            "wiki_entry_id": "wiki-keep",
            "assessment_id": "card-keep",
        },
        {
            "id": "plan-drop",
            "item_type": "flashcard",
            "wiki_entry_id": "wiki-drop",
            "assessment_id": "card-drop",
            "visual": {"storage_path": "ws/knowledge/project-1/visuals/plan-drop/map.png"},
        },
        {
            "id": "plan-question",
            "item_type": "question",
            "wiki_entry_id": "wiki-drop",
            "assessment_id": "quiz-drop",
        },
    ]
    deleted_files: list[str] = []

    class Projects:
        async def list_plans(self, project_id: str) -> list[dict[str, Any]]:
            assert project_id == "project-1"
            return plans

        async def list_assessments(self, table: str, project_id: str) -> list[dict[str, Any]]:
            assert project_id == "project-1"
            if table == "flashcards":
                return [
                    {"id": "card-keep", "citations": [{"uri": "wiki://wiki-keep"}]},
                    {"id": "card-drop", "citations": [{"uri": "wiki://wiki-drop"}]},
                ]
            if table == "quizzes":
                return [{"id": "quiz-drop", "citations": [{"uri": "wiki://wiki-drop"}]}]
            return []

        async def delete_rows(self, table: str, row_ids: list[str]) -> None:
            removed.append((table, row_ids))

    class Storage:
        async def delete(self, *, bucket: str, path: str) -> None:
            assert bucket == "sources"
            deleted_files.append(path)

    service.projects = Projects()
    service.settings = type("Settings", (), {"sources_bucket": "sources"})()
    asyncio.run(
        service.delete_entry(
            {"id": "project-1", "status": "composing"},
            plans[1],
            storage=Storage(),
        )
    )

    assert ("flashcards", ["card-drop"]) in removed
    assert ("quizzes", ["quiz-drop"]) in removed
    assert ("scenarios", []) in removed
    assert ("knowledge_item_plans", ["plan-drop", "plan-question"]) in removed
    assert deleted_files == ["ws/knowledge/project-1/visuals/plan-drop/map.png"]
    assert all("card-keep" not in ids and "plan-keep" not in ids for _, ids in removed)


def test_delete_entry_refuses_a_question_plan() -> None:
    service = KnowledgeProjectService.__new__(KnowledgeProjectService)

    with pytest.raises(KnowledgeProjectError, match="Only an entry"):
        asyncio.run(
            service.delete_entry(
                {"id": "project-1", "status": "composing"},
                {"id": "plan-q", "item_type": "question", "wiki_entry_id": "wiki-1"},
            )
        )


def test_delete_refuses_a_project_that_is_already_drafting() -> None:
    service = KnowledgeProjectService.__new__(KnowledgeProjectService)

    with pytest.raises(KnowledgeProjectError, match="current run"):
        asyncio.run(service.delete_project({"id": "project-1", "status": "drafting"}))


def test_attach_finishes_a_pack_with_no_images_and_copies_one_that_has_a_file() -> None:
    service = KnowledgeProjectService.__new__(KnowledgeProjectService)
    visual = {"storage_path": "ws/knowledge/project-1/visuals/plan-file/stem.png", "kind": "diagram"}
    project = {
        "id": "project-1",
        "status": "ready",
        "error": "Could not queue the image update.",
    }
    quizzes = {
        "quiz-file": {"id": "quiz-file", "visual": None},
        "quiz-empty": {"id": "quiz-empty", "visual": {"storage_path": "stale.png"}},
    }
    plans = [
        {
            "id": "plan-file",
            "item_type": "question",
            "assessment_id": "quiz-file",
            "visual": visual,
        },
        {
            "id": "plan-empty",
            "item_type": "question",
            "assessment_id": "quiz-empty",
            "visual": None,
        },
    ]

    class Projects:
        async def list_plans(self, project_id: str) -> list[dict[str, Any]]:
            assert project_id == "project-1"
            return plans

        async def update_row(self, table: str, row_id: str, payload: dict[str, Any]) -> dict[str, Any]:
            assert table == "quizzes"
            quizzes[row_id] = {**quizzes[row_id], **payload}
            return quizzes[row_id]

        async def update(self, project_id: str, changes: dict[str, Any]) -> dict[str, Any]:
            assert project_id == "project-1"
            project.update(changes)
            return project

    service.projects = Projects()
    updated = asyncio.run(service.start_attach(project))

    assert updated["status"] == "ready"
    assert updated["error"] is None
    assert quizzes["quiz-file"]["visual"] == visual
    assert quizzes["quiz-empty"]["visual"] is None


def test_attach_refuses_a_project_that_is_still_drafting() -> None:
    service = KnowledgeProjectService.__new__(KnowledgeProjectService)

    with pytest.raises(KnowledgeProjectError, match="not ready"):
        asyncio.run(service.start_attach({"id": "project-1", "status": "drafting"}))


def test_attach_skips_a_plan_without_a_file_and_clears_a_removed_image() -> None:
    db = _MemoryDb()
    db.runs["run-2"] = {"id": "run-2", "pipeline": [{"step": "attach-visuals", "status": "pending"}]}
    db.projects["project-1"] = {"id": "project-1", "visual_run_id": "run-2"}
    db.plans = [
        {
            "id": "plan-file",
            "knowledge_project_id": "project-1",
            "item_type": "question",
            "assessment_id": "quiz-1",
            "visual": {"storage_path": "ws/knowledge/project-1/visuals/plan-file/stem.png"},
        },
        {
            "id": "plan-empty",
            "knowledge_project_id": "project-1",
            "item_type": "scenario",
            "assessment_id": "scenario-1",
            "visual": None,
        },
    ]
    db.assessments["quizzes"] = [{"id": "quiz-1", "knowledge_project_id": "project-1", "visual": None}]
    db.assessments["scenarios"] = [
        {"id": "scenario-1", "knowledge_project_id": "project-1", "visual": {"storage_path": "old.png"}},
    ]
    runner = KnowledgeRunner(db=db)

    runner.attach("run-2")

    quiz = db.assessments["quizzes"][0]
    scenario = db.assessments["scenarios"][0]
    assert quiz["visual"]["storage_path"].endswith("stem.png")
    assert scenario["visual"] is None
    assert db.runs["run-2"]["pipeline"][0]["status"] == "completed"
    assert db.projects["project-1"]["status"] == "ready"


class _Projects:
    def __init__(self) -> None:
        self.created: dict[str, Any] | None = None
        self.plans: list[dict[str, Any]] = []
        self.quizzes: list[dict[str, Any]] = []
        self.flashcards: list[dict[str, Any]] = []

    async def create(self, row: dict[str, Any]) -> dict[str, Any]:
        self.created = {**row, "id": "project-1", "created_at": "2026-10-05T00:00:00Z", "updated_at": "2026-10-05T00:00:00Z"}
        return self.created

    async def update(self, project_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        assert self.created is not None
        self.created = {**self.created, **changes, "id": project_id}
        return self.created

    async def insert_plans(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        start = len(self.plans)
        saved = [{**row, "id": f"plan-{start + index}"} for index, row in enumerate(rows, start=1)]
        self.plans.extend(saved)
        return saved

    async def update_plan(self, plan_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        for index, plan in enumerate(self.plans):
            if plan.get("id") == plan_id:
                self.plans[index] = {**plan, **changes}
                return self.plans[index]
        raise AssertionError(plan_id)

    async def update_row(self, table: str, row_id: str, payload: dict[str, Any]) -> dict[str, Any] | None:
        assert table == "quizzes"
        for index, quiz in enumerate(self.quizzes):
            if quiz.get("id") == row_id:
                self.quizzes[index] = {**quiz, **payload}
                return self.quizzes[index]
        return None

    async def insert_rows(self, table: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if table == "flashcards":
            cards = [{**row, "id": f"card-{len(self.flashcards) + index}"} for index, row in enumerate(rows, start=1)]
            self.flashcards.extend(cards)
            return cards
        saved = [{**row, "id": f"quiz-{len(self.quizzes) + index}"} for index, row in enumerate(rows, start=1)]
        if table == "quizzes":
            self.quizzes.extend(saved)
        return saved


class _Runs:
    def __init__(self) -> None:
        self.created: dict[str, Any] | None = None

    async def create(self, row: dict[str, Any]) -> dict[str, Any]:
        self.created = {**row, "id": "run-1"}
        return self.created

    async def update(self, run_id: str, changes: dict[str, Any]) -> None:
        assert self.created is not None
        self.created.update(changes)


class _Batches:
    def __init__(self) -> None:
        self.row: dict[str, Any] | None = None

    async def insert(self, row: dict[str, Any]) -> dict[str, Any]:
        self.row = row
        return row


class _Storage:
    def __init__(self) -> None:
        self.uploaded: str | None = None
        self.uploads: list[dict[str, Any]] = []

    async def upload(self, **kwargs: Any) -> None:
        self.uploaded = kwargs["path"]
        self.uploads.append(kwargs)


def test_a_notes_file_is_refused_and_does_not_start_structuring() -> None:
    projects = _Projects()
    batches = _Batches()
    runs = _Runs()
    service = KnowledgeProjectService(
        projects=projects,
        production_runs=runs,
        batches=batches,
        wiki_entries=object(),
        settings=get_settings(),
    )

    with pytest.raises(KnowledgeProjectError, match="JSON file"):
        asyncio.run(service.create(
            workspace_id="ws-1",
            owner_id="user-1",
            workspace_slug="acme",
            title="Campaign notes",
            source={"id": "book-1", "slug": "warfighting", "status": "ready", "source_kind": "document"},
            raw_notes="",
            filename="notes.md",
            content_type="text/markdown",
            content=b"# Notes\n",
            storage=_Storage(),
        ))

    assert projects.created is None
    assert batches.row is None
    assert runs.created is None


class _Wiki:
    def __init__(self) -> None:
        self.inserted: list[dict[str, Any]] = []
        self.existing: list[dict[str, Any]] = []

    async def list_for_workspace(self, workspace_id: str, **kwargs: Any) -> list[dict[str, Any]]:
        del workspace_id, kwargs
        return self.existing

    async def insert_many(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        saved = [{**row, "id": f"wiki-{index}"} for index, row in enumerate(rows, start=1)]
        self.inserted.extend(saved)
        return saved

    async def update(self, entry_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return {"id": entry_id, **payload}


def test_json_notes_are_stored_on_the_source_and_written_immediately() -> None:
    projects = _Projects()
    batches = _Batches()
    runs = _Runs()
    wiki = _Wiki()
    storage = _Storage()
    service = KnowledgeProjectService(
        projects=projects,
        production_runs=runs,
        batches=batches,
        wiki_entries=wiki,
        settings=get_settings(),
    )
    content = (Path(__file__).parent / "fixtures" / "warfighting-chapter-1.json").read_bytes()

    asyncio.run(service.create(
        workspace_id="ws-1",
        owner_id="user-1",
        workspace_slug="acme",
        title="Chapter 1",
        source={"id": "book-1", "slug": "warfighting", "status": "ready", "source_kind": "document"},
        raw_notes="",
        filename="warfighting-chapter-1.json",
        content_type="application/json",
        content=content,
        storage=storage,
    ))

    assert runs.created is None
    assert batches.row is None
    assert storage.uploaded == "acme/warfighting/knowledge/project-1/warfighting-chapter-1.json"
    assert projects.created is not None
    assert projects.created["status"] == "composing"
    assert projects.plans
    terms = [row for row in wiki.inserted if row["entry_kind"] == "term"]
    lists = [row for row in wiki.inserted if row["entry_kind"] == "list"]
    assert len(lists) == 5
    assert len(terms) >= 23
    friction = next(row for row in terms if row["preferred_label"] == "Friction")
    assert friction["definition"].startswith("The collective force that resists all action")
    assert friction["evidence"] == [{"source_id": "book-1"}]
    assert friction["origin"]["section_title"] == "Chapter 1"
    assert friction["origin"]["knowledge_project_id"] == "project-1"


def test_json_elos_use_the_project_title_and_are_not_flashcards() -> None:
    commission = "Explain the moral and professional obligations reposed in a USMC officer by the Commission."
    oath = "Explain the relationship between the Officer Oath and unlimited liability."
    projects = _Projects()
    wiki = _Wiki()
    service = KnowledgeProjectService(
        projects=projects,
        production_runs=_Runs(),
        batches=_Batches(),
        wiki_entries=wiki,
        settings=get_settings(),
    )
    content = json.dumps(
        {
            "elos": [
                {"elo": commission, "response": "A commission is a grant of authority."},
                {"elo": oath, "response": "The oath commits the officer to unlimited liability."},
            ],
            "terms": [
                {
                    "term": "Special Trust and Confidence",
                    "definition": "The presumption of character that underwrites command.",
                    "elo_reference": commission,
                },
            ],
            "lists": [
                {
                    "concept": "The Four Commissioning Virtues",
                    "overview": "The qualities attested in every commission.",
                    "elo_reference": commission,
                    "items": [{"name": "Fidelity", "details": "Unswerving allegiance."}],
                },
            ],
        },
    ).encode()

    asyncio.run(service.create(
        workspace_id="ws-1",
        owner_id="user-1",
        workspace_slug="acme",
        title="Chapter 1 - Armed Forces Officer",
        source={"id": "book-1", "slug": "armed-forces-officer", "status": "ready", "source_kind": "document"},
        raw_notes="",
        filename="afo-chapter1-elos.json",
        content_type="application/json",
        content=content,
        storage=_Storage(),
        phase="II",
    ))

    elos = [row for row in wiki.inserted if row["entry_kind"] == "elo"]
    assert [row["preferred_label"] for row in elos] == [commission, oath]
    assert [row["origin"]["elo_index"] for row in elos] == [0, 1]
    assert elos[0]["origin"]["section_title"] == "Chapter 1 - Armed Forces Officer"
    assert elos[0]["origin"]["knowledge_project_id"] == "project-1"
    assert elos[0]["definition"] == "A commission is a grant of authority."
    assert all(row["phase"] == "II" for row in wiki.inserted)
    term = next(row for row in wiki.inserted if row["preferred_label"] == "Special Trust and Confidence")
    assert term["origin"]["elo_reference"] == commission
    elo_ids = {row["id"] for row in elos}
    assert projects.plans
    assert all(plan["wiki_entry_id"] not in elo_ids for plan in projects.plans)
    assert any(plan["wiki_entry_id"] == term["id"] for plan in projects.plans)


def test_question_pack_writes_abbreviations_and_quizzes_without_a_draft() -> None:
    projects = _Projects()
    wiki = _Wiki()
    service = KnowledgeProjectService(
        projects=projects,
        production_runs=_Runs(),
        batches=_Batches(),
        wiki_entries=wiki,
        settings=get_settings(),
    )
    content = json.dumps(
        {
            "metadata": {"document_title": "Warfighting - Abbreviations", "total_questions": 1, "total_abbreviations": 1},
            "abbreviations": [
                {
                    "abbreviation": "MEF",
                    "title": "Marine Expeditionary Force",
                    "definition": "The largest MAGTF.",
                    "category": "MAGTF",
                },
            ],
            "questions": [
                {
                    "question": "What does MEF stand for?",
                    "abbreviation": "MEF",
                    "correct": ["Marine Expeditionary Force", "A Marine expeditionary force"],
                    "distractors": [
                        {"text": "Marine Expeditionary Brigade", "misconception": "MEB is the mid-sized MAGTF."},
                    ],
                    "explanation": "MEF is the largest MAGTF.",
                    "difficulty": "easy",
                    "bloom_level": "remember",
                },
            ],
        },
    ).encode()

    asyncio.run(service.create(
        workspace_id="ws-1",
        owner_id="user-1",
        workspace_slug="acme",
        title="Abbreviations",
        source={"id": "book-1", "slug": "warfighting", "status": "ready", "source_kind": "document"},
        raw_notes="",
        filename="abbreviations.json",
        content_type="application/json",
        content=content,
        storage=_Storage(),
    ))

    assert projects.created is not None
    assert projects.created["status"] == "composing"
    abbreviation = next(row for row in wiki.inserted if row["entry_kind"] == "abbreviation")
    assert abbreviation["preferred_label"] == "MEF"
    assert abbreviation["definition"] == "The largest MAGTF."
    assert abbreviation["significance"] == "Marine Expeditionary Force"
    assert abbreviation["aliases"] == ["Marine Expeditionary Force"]
    assert abbreviation["category"] == "MAGTF"
    assert projects.quizzes
    quiz = projects.quizzes[0]
    assert quiz["question"] == "What does MEF stand for?"
    assert quiz["correct_answer"] in quiz["options"]
    assert "Marine Expeditionary Force" in quiz["answer_pool"]["correct"]
    assert quiz["origin"]["source"] == "book_practice"
    assert quiz["origin"]["from"] == "structured_notes"
    assert quiz["citations"] == [{"uri": f"wiki://{abbreviation['id']}", "type": "wiki"}]
    flashcards = [plan for plan in projects.plans if plan["item_type"] == "flashcard"]
    questions = [plan for plan in projects.plans if plan["item_type"] == "question"]
    assert flashcards[0]["wiki_entry_id"] == abbreviation["id"]
    assert flashcards[0]["enabled"] is True
    assert questions[0]["assessment_id"] == quiz["id"]
    assert questions[0]["wiki_entry_id"] == abbreviation["id"]


def test_abbreviations_without_questions_stay_composing() -> None:
    projects = _Projects()
    wiki = _Wiki()
    service = KnowledgeProjectService(
        projects=projects,
        production_runs=_Runs(),
        batches=_Batches(),
        wiki_entries=wiki,
        settings=get_settings(),
    )
    content = json.dumps(
        {
            "abbreviations": [
                {
                    "abbreviation": "MEB",
                    "title": "Marine Expeditionary Brigade",
                    "definition": "The mid-sized MAGTF.",
                },
            ],
        },
    ).encode()

    asyncio.run(service.create(
        workspace_id="ws-1",
        owner_id="user-1",
        workspace_slug="acme",
        title="Abbreviations",
        source={"id": "book-1", "slug": "warfighting", "status": "ready", "source_kind": "document"},
        raw_notes="",
        filename="abbreviations.json",
        content_type="application/json",
        content=content,
        storage=_Storage(),
    ))

    assert projects.created is not None
    assert projects.created["status"] == "composing"
    assert wiki.inserted[0]["entry_kind"] == "abbreviation"
    assert projects.plans[0]["item_type"] == "flashcard"
    assert projects.plans[0]["enabled"] is True
    assert projects.quizzes == []


def _question_pack_service(wiki: _Wiki | None = None) -> tuple[KnowledgeProjectService, _Projects, _Wiki]:
    projects = _Projects()
    entries = wiki or _Wiki()
    service = KnowledgeProjectService(
        projects=projects,
        production_runs=_Runs(),
        batches=_Batches(),
        wiki_entries=entries,
        settings=get_settings(),
    )
    return service, projects, entries


def test_questions_without_wiki_entries_open_ready() -> None:
    service, projects, _wiki = _question_pack_service()
    content = json.dumps(
        {
            "questions": [
                {
                    "question": "Which force is the largest MAGTF?",
                    "correct": ["MEF"],
                    "distractors": [{"text": "MEB"}],
                },
            ],
        },
    ).encode()

    asyncio.run(service.create(
        workspace_id="ws-1",
        owner_id="user-1",
        workspace_slug="acme",
        title="Questions",
        source={"id": "book-1", "slug": "warfighting", "status": "ready", "source_kind": "document"},
        raw_notes="",
        filename="questions.json",
        content_type="application/json",
        content=content,
        storage=_Storage(),
    ))

    assert projects.created is not None
    assert projects.created["status"] == "ready"
    assert projects.quizzes[0]["citations"] == []
    assert projects.quizzes[0].get("visual") is None
    assert projects.plans[0]["visual"] is None


def _class_questions() -> bytes:
    return json.dumps(
        {
            "questions": [
                {
                    "question": "Which force is the largest MAGTF?",
                    "correct": ["MEF"],
                    "distractors": [{"text": "MEB"}],
                },
            ],
        },
    ).encode()


def test_class_question_pack_is_saved_without_a_book() -> None:
    service, projects, wiki = _question_pack_service()

    asyncio.run(service.create(
        workspace_id="ws-1",
        owner_id="user-1",
        workspace_slug="acme",
        title="Practice",
        source=None,
        lesson={"id": "lesson-1", "title": "Warfighting"},
        raw_notes="",
        filename="questions.json",
        content_type="application/json",
        content=_class_questions(),
        storage=_Storage(),
    ))

    assert projects.created is not None
    assert projects.created["source_id"] is None
    assert projects.created["lesson_id"] == "lesson-1"
    assert projects.created["status"] == "ready"
    assert wiki.inserted == []
    quiz = projects.quizzes[0]
    assert quiz["question"] == "Which force is the largest MAGTF?"
    assert quiz["source_id"] is None
    assert quiz["lesson_id"] == "lesson-1"
    assert quiz["origin"]["source"] == "lesson_practice"


def _many_class_questions() -> bytes:
    return json.dumps(
        {
            "questions": [
                {
                    "question": "Which force is the largest MAGTF?",
                    "term": "Land Navigation",
                    "correct": ["MEF"],
                    "distractors": ["MEB"],
                },
                {
                    "question": "Which force is the mid-sized MAGTF?",
                    "term": "tactical planning",
                    "correct": ["MEB"],
                    "distractors": ["MEF"],
                },
            ],
        },
    ).encode()


def test_many_class_pack_files_each_question_on_its_class() -> None:
    service, projects, wiki = _question_pack_service()
    wiki.existing = [
        {
            "id": "wiki-land",
            "entry_kind": "term",
            "preferred_label": "Land Navigation",
            "aliases": [],
        },
    ]

    asyncio.run(service.create(
        workspace_id="ws-1",
        owner_id="user-1",
        workspace_slug="acme",
        title="Phase I",
        source=None,
        raw_notes="",
        filename="questions.json",
        content_type="application/json",
        content=_many_class_questions(),
        storage=_Storage(),
        many_classes=True,
        class_catalog=[
            {"id": "lesson-land", "title": "Land Navigation"},
            {"id": "lesson-plan", "title": "Tactical Planning"},
        ],
    ))

    assert projects.created is not None
    assert projects.created["source_id"] is None
    assert projects.created["lesson_id"] is None
    assert [quiz["source_id"] for quiz in projects.quizzes] == ["lesson-land", "lesson-plan"]
    assert [quiz["lesson_id"] for quiz in projects.quizzes] == [None, None]
    assert projects.quizzes[0]["citations"] == []
    assert projects.quizzes[0]["origin"]["source"] == "book_practice"


def test_many_class_pack_rejects_an_unknown_class_before_insert() -> None:
    service, projects, _wiki = _question_pack_service()

    with pytest.raises(KnowledgeProjectError, match="No source named SAPR Policy"):
        asyncio.run(service.create(
            workspace_id="ws-1",
            owner_id="user-1",
            workspace_slug="acme",
            title="Phase I",
            source=None,
            raw_notes="",
            filename="questions.json",
            content_type="application/json",
            content=json.dumps(
                {
                    "questions": [
                        {
                            "question": "Who must report?",
                            "term": "SAPR Policy",
                            "correct": ["Every Marine"],
                            "distractors": ["Only the commander"],
                        },
                    ],
                },
            ).encode(),
            storage=_Storage(),
            many_classes=True,
            class_catalog=[{"id": "lesson-land", "title": "Land Navigation"}],
        ))

    assert projects.created is None
    assert projects.quizzes == []


def _class_guide() -> bytes:
    return json.dumps(
        {
            "terms": [
                {
                    "term": "Friction",
                    "definition": "Resistance that slows action.",
                    "category": "Warfighting",
                    "importance": "essential",
                },
            ],
            "lists": [
                {
                    "concept": "The three MAGTFs",
                    "overview": "Marine air-ground task forces by size.",
                    "items": [{"name": "MEF", "details": "The largest."}],
                },
            ],
            "abbreviations": [
                {
                    "abbreviation": "MEB",
                    "title": "Marine Expeditionary Brigade",
                    "definition": "The mid-sized MAGTF.",
                },
            ],
            "compares": [
                {
                    "a": "Offense",
                    "b": "Defense",
                    "overview": "Both are forms of combat.",
                    "diffs": [
                        {
                            "dimension": "Initiative",
                            "a": "Seizes it.",
                            "b": "Yields it.",
                        },
                    ],
                },
            ],
        },
    ).encode()


def test_class_guide_writes_wiki_entries_without_a_book() -> None:
    service, projects, wiki = _question_pack_service()

    asyncio.run(service.create(
        workspace_id="ws-1",
        owner_id="user-1",
        workspace_slug="acme",
        title="Udemy",
        source=None,
        lesson={"id": "lesson-1", "title": "Udemy"},
        raw_notes="",
        filename="guide.json",
        content_type="application/json",
        content=_class_guide(),
        storage=_Storage(),
    ))

    assert projects.created is not None
    assert projects.created["source_id"] is None
    assert projects.created["lesson_id"] == "lesson-1"
    assert projects.created["status"] == "composing"
    kinds = {row["entry_kind"] for row in wiki.inserted}
    assert kinds == {"term", "list", "abbreviation", "compare"}
    for row in wiki.inserted:
        assert row["evidence"] == []
        assert row["origin"]["lesson_id"] == "lesson-1"
        assert row["origin"]["knowledge_project_id"] == "project-1"
        assert "source_id" not in row["origin"]
    assert projects.flashcards
    assert all(card["source_id"] is None for card in projects.flashcards)
    assert {plan["item_type"] for plan in projects.plans} == {"flashcard"}


def test_book_guide_writes_the_same_wiki_kinds_on_the_source() -> None:
    service, projects, wiki = _question_pack_service()

    asyncio.run(service.create(
        workspace_id="ws-1",
        owner_id="user-1",
        workspace_slug="acme",
        title="Udemy",
        source={"id": "book-1", "slug": "security-plus", "status": "ready", "source_kind": "document"},
        raw_notes="",
        filename="guide.json",
        content_type="application/json",
        content=_class_guide(),
        storage=_Storage(),
    ))

    assert projects.created is not None
    assert projects.created["source_id"] == "book-1"
    assert projects.created.get("lesson_id") is None
    assert projects.created["status"] == "composing"
    kinds = {row["entry_kind"] for row in wiki.inserted}
    assert kinds == {"term", "list", "abbreviation", "compare"}
    for row in wiki.inserted:
        assert row["evidence"] == [{"source_id": "book-1"}]
        assert "lesson_id" not in row["origin"]


def test_pasted_notes_are_refused_for_a_book_and_a_class() -> None:
    book, book_projects, _book_wiki = _question_pack_service()
    with pytest.raises(KnowledgeProjectError, match="Pasted notes"):
        asyncio.run(book.create(
            workspace_id="ws-1",
            owner_id="user-1",
            workspace_slug="acme",
            title="Notes",
            source={"id": "book-1", "slug": "security-plus", "status": "ready", "source_kind": "document"},
            raw_notes="Friction slows action.",
            filename=None,
            content_type=None,
            content=None,
            storage=_Storage(),
        ))
    assert book_projects.created is None

    lesson, lesson_projects, _lesson_wiki = _question_pack_service()
    with pytest.raises(KnowledgeProjectError, match="Pasted notes"):
        asyncio.run(lesson.create(
            workspace_id="ws-1",
            owner_id="user-1",
            workspace_slug="acme",
            title="Notes",
            lesson={"id": "lesson-1", "title": "Udemy"},
            raw_notes="Friction slows action.",
            filename=None,
            content_type=None,
            content=None,
            storage=_Storage(),
        ))
    assert lesson_projects.created is None


def test_many_class_pack_rejects_wiki_entries() -> None:
    service, projects, _wiki = _question_pack_service()

    with pytest.raises(KnowledgeProjectError, match="source"):
        asyncio.run(service.create(
            workspace_id="ws-1",
            owner_id="user-1",
            workspace_slug="acme",
            title="Abbreviations",
            source=None,
            raw_notes="",
            filename="abbreviations.json",
            content_type="application/json",
            content=_class_guide(),
            storage=_Storage(),
            many_classes=True,
            class_catalog=[{"id": "lesson-1", "title": "Udemy"}],
        ))

    assert projects.created is None


def test_class_upload_rejects_a_notes_file() -> None:
    service, _projects, _wiki = _question_pack_service()

    with pytest.raises(KnowledgeProjectError, match="JSON file"):
        asyncio.run(service.create(
            workspace_id="ws-1",
            owner_id="user-1",
            workspace_slug="acme",
            title="Notes",
            source=None,
            lesson={"id": "lesson-1", "title": "Warfighting"},
            raw_notes="",
            filename="notes.md",
            content_type="text/markdown",
            content=b"Friction slows action.",
            storage=_Storage(),
        ))


PNG = b"\x89PNG\r\n\x1a\n" + b"pixels"


def _questions_with_image(*, image: dict[str, str] | None) -> bytes:
    second: dict[str, Any] = {
        "question": "What does the picture show?",
        "correct": ["A column"],
        "distractors": ["A line"],
    }
    if image is not None:
        second["image"] = image
    return json.dumps(
        {
            "questions": [
                {
                    "question": "Which force is the largest MAGTF?",
                    "correct": ["MEF"],
                    "distractors": ["MEB"],
                },
                second,
            ],
        },
    ).encode()


def test_question_image_is_stored_on_the_plan_and_the_quiz() -> None:
    service, projects, _wiki = _question_pack_service()
    storage = _Storage()

    asyncio.run(service.create(
        workspace_id="ws-1",
        owner_id="user-1",
        workspace_slug="acme",
        title="Questions",
        source={"id": "book-1", "slug": "warfighting", "status": "ready", "source_kind": "document"},
        raw_notes="",
        filename="questions.json",
        content_type="application/json",
        content=_questions_with_image(image={"filename": "figure.png", "alt": "A formation"}),
        images={"figure.png": PNG},
        storage=storage,
    ))

    assert projects.created is not None
    assert projects.created["status"] == "ready"
    assert projects.quizzes[0].get("visual") is None
    visual = projects.quizzes[1]["visual"]
    assert visual["kind"] == "diagram"
    assert visual["placement"] == "stem"
    assert visual["alt"] == "A formation"
    assert visual["filename"] == "figure.png"
    assert visual["storage_path"].endswith("/visuals/plan-2/figure.png")
    plan = next(row for row in projects.plans if row["assessment_id"] == "quiz-2")
    assert plan["visual"]["placement"] == "stem"
    stored = next(item for item in storage.uploads if "/visuals/" in item["path"])
    assert stored["content"] == PNG
    assert stored["content_type"] == "image/png"


def test_missing_question_image_fails_before_quizzes_are_written() -> None:
    service, projects, _wiki = _question_pack_service()

    with pytest.raises(KnowledgeProjectError, match="figure.png"):
        asyncio.run(service.create(
            workspace_id="ws-1",
            owner_id="user-1",
            workspace_slug="acme",
            title="Questions",
            source={"id": "book-1", "slug": "warfighting", "status": "ready", "source_kind": "document"},
            raw_notes="",
            filename="questions.json",
            content_type="application/json",
            content=_questions_with_image(image={"filename": "figure.png", "alt": ""}),
            images={},
            storage=_Storage(),
        ))

    assert projects.created is None
    assert projects.quizzes == []


def test_unusable_question_image_fails_before_quizzes_are_written() -> None:
    service, projects, _wiki = _question_pack_service()

    with pytest.raises(KnowledgeProjectError, match="does not look like"):
        asyncio.run(service.create(
            workspace_id="ws-1",
            owner_id="user-1",
            workspace_slug="acme",
            title="Questions",
            source={"id": "book-1", "slug": "warfighting", "status": "ready", "source_kind": "document"},
            raw_notes="",
            filename="questions.json",
            content_type="application/json",
            content=_questions_with_image(image={"filename": "figure.png", "alt": ""}),
            images={"figure.png": b"not a png"},
            storage=_Storage(),
        ))

    assert projects.created is None
    assert projects.quizzes == []


def test_question_can_cite_an_existing_term() -> None:
    wiki = _Wiki()
    wiki.existing = [
        {"id": "wiki-friction", "preferred_label": "Friction", "entry_kind": "term", "definition": "Resistance."},
    ]
    service, projects, _wiki = _question_pack_service(wiki)
    content = json.dumps(
        {
            "questions": [
                {
                    "question": "What resists action in war?",
                    "term": "Friction",
                    "correct": ["Friction"],
                    "distractors": [{"text": "Tempo"}],
                },
            ],
        },
    ).encode()

    asyncio.run(service.create(
        workspace_id="ws-1",
        owner_id="user-1",
        workspace_slug="acme",
        title="Questions",
        source={"id": "book-1", "slug": "warfighting", "status": "ready", "source_kind": "document"},
        raw_notes="",
        filename="questions.json",
        content_type="application/json",
        content=content,
        storage=_Storage(),
    ))

    assert projects.quizzes[0]["citations"] == [{"uri": "wiki://wiki-friction", "type": "wiki"}]


def test_unknown_question_citation_is_omitted() -> None:
    service, projects, _wiki = _question_pack_service()
    content = json.dumps(
        {
            "questions": [
                {
                    "question": "What does MEF stand for?",
                    "abbreviation": "MEF",
                    "correct": ["Marine Expeditionary Force"],
                    "distractors": [{"text": "Marine Expeditionary Brigade"}],
                },
            ],
        },
    ).encode()

    asyncio.run(service.create(
        workspace_id="ws-1",
        owner_id="user-1",
        workspace_slug="acme",
        title="Questions",
        source={"id": "book-1", "slug": "warfighting", "status": "ready", "source_kind": "document"},
        raw_notes="",
        filename="questions.json",
        content_type="application/json",
        content=content,
        storage=_Storage(),
    ))

    assert projects.created is not None
    assert projects.created["status"] == "ready"
    assert projects.quizzes[0]["citations"] == []


def test_abbreviation_tag_matches_a_longer_concept_name() -> None:
    service, projects, wiki = _question_pack_service()
    content = json.dumps(
        {
            "lists": [
                {
                    "concept": "DAD Triad",
                    "overview": "Disclosure, alteration, and denial.",
                    "items": ["Disclosure", "Alteration", "Denial"],
                },
            ],
            "questions": [
                {
                    "question": "Which DAD element is alteration?",
                    "abbreviation": "DAD",
                    "correct": ["Integrity"],
                    "distractors": [{"text": "Confidentiality"}],
                },
            ],
        },
    ).encode()

    asyncio.run(service.create(
        workspace_id="ws-1",
        owner_id="user-1",
        workspace_slug="acme",
        title="Chapter 1",
        source={"id": "book-1", "slug": "security-plus", "status": "ready", "source_kind": "document"},
        raw_notes="",
        filename="Chapter-1.json",
        content_type="application/json",
        content=content,
        storage=_Storage(),
    ))

    dad = next(row for row in wiki.inserted if row["preferred_label"] == "DAD Triad")
    assert projects.quizzes[0]["citations"] == [{"uri": f"wiki://{dad['id']}", "type": "wiki"}]


_WARFIGHTING_SOURCE = {
    "id": "src-warfighting",
    "filename": "warfighting.pdf",
    "source_metadata": {"display_name": "MCDP 1 Warfighting"},
    "status": "awaiting_file",
}


def test_named_source_is_stored_on_wiki_questions_and_flashcards() -> None:
    service, projects, wiki = _question_pack_service()
    content = json.dumps(
        {
            "terms": [
                {
                    "term": "Friction",
                    "definition": "Resistance that slows action.",
                    "source": "MCDP 1 Warfighting",
                },
            ],
            "questions": [
                {
                    "question": "What resists action?",
                    "term": "Friction",
                    "correct": ["Friction"],
                    "distractors": ["Tempo"],
                    "source": "mcdp 1 warfighting",
                },
            ],
        },
    ).encode()

    asyncio.run(service.create(
        workspace_id="ws-1",
        owner_id="user-1",
        workspace_slug="acme",
        title="Chapter 1",
        source={"id": "book-1", "slug": "security-plus", "status": "ready", "source_kind": "document"},
        raw_notes="",
        filename="chapter-1.json",
        content_type="application/json",
        content=content,
        storage=_Storage(),
        source_catalog=[_WARFIGHTING_SOURCE],
    ))

    term = wiki.inserted[0]
    assert term["evidence"] == [{"source_id": "src-warfighting"}]
    assert term["origin"]["source_id"] == "src-warfighting"
    assert projects.quizzes[0]["source_id"] == "src-warfighting"
    assert projects.flashcards[0]["source_id"] == "src-warfighting"


def test_unknown_source_name_rejects_the_upload() -> None:
    service, projects, wiki = _question_pack_service()
    content = json.dumps(
        {
            "terms": [
                {
                    "term": "Friction",
                    "definition": "Resistance that slows action.",
                    "source": "Missing Book",
                },
            ],
        },
    ).encode()

    with pytest.raises(KnowledgeProjectError, match="No source named Missing Book"):
        asyncio.run(service.create(
            workspace_id="ws-1",
            owner_id="user-1",
            workspace_slug="acme",
            title="Chapter 1",
            source={"id": "book-1", "slug": "security-plus", "status": "ready", "source_kind": "document"},
            raw_notes="",
            filename="chapter-1.json",
            content_type="application/json",
            content=content,
            storage=_Storage(),
            source_catalog=[_WARFIGHTING_SOURCE],
        ))

    assert projects.created is None
    assert wiki.inserted == []


def test_duplicate_source_name_rejects_the_upload() -> None:
    service, projects, wiki = _question_pack_service()
    content = json.dumps(
        {
            "terms": [
                {
                    "term": "Friction",
                    "definition": "Resistance that slows action.",
                    "source": "MCDP 1 Warfighting",
                },
            ],
        },
    ).encode()

    with pytest.raises(KnowledgeProjectError, match="More than one source is named MCDP 1 Warfighting"):
        asyncio.run(service.create(
            workspace_id="ws-1",
            owner_id="user-1",
            workspace_slug="acme",
            title="Chapter 1",
            source={"id": "book-1", "slug": "security-plus", "status": "ready", "source_kind": "document"},
            raw_notes="",
            filename="chapter-1.json",
            content_type="application/json",
            content=content,
            storage=_Storage(),
            source_catalog=[
                _WARFIGHTING_SOURCE,
                {**_WARFIGHTING_SOURCE, "id": "src-warfighting-2"},
            ],
        ))

    assert projects.created is None
    assert wiki.inserted == []


def test_omitted_source_keeps_the_upload_home() -> None:
    service, projects, wiki = _question_pack_service()
    content = json.dumps(
        {
            "terms": [
                {"term": "Friction", "definition": "Resistance that slows action."},
            ],
            "questions": [
                {
                    "question": "What resists action?",
                    "correct": ["Friction"],
                    "distractors": ["Tempo"],
                },
            ],
        },
    ).encode()

    asyncio.run(service.create(
        workspace_id="ws-1",
        owner_id="user-1",
        workspace_slug="acme",
        title="Chapter 1",
        source={"id": "book-1", "slug": "security-plus", "status": "ready", "source_kind": "document"},
        raw_notes="",
        filename="chapter-1.json",
        content_type="application/json",
        content=content,
        storage=_Storage(),
        source_catalog=[_WARFIGHTING_SOURCE],
    ))

    assert wiki.inserted[0]["evidence"] == [{"source_id": "book-1"}]
    assert "source_id" not in wiki.inserted[0]["origin"]
    assert projects.quizzes[0]["source_id"] == "book-1"
    assert projects.flashcards[0]["source_id"] == "book-1"


def test_json_can_land_on_a_source_waiting_for_a_file() -> None:
    service, projects, wiki = _question_pack_service()
    content = json.dumps(
        {
            "terms": [
                {"term": "Friction", "definition": "Resistance that slows action."},
            ],
            "questions": [
                {
                    "question": "What resists action?",
                    "correct": ["Friction"],
                    "distractors": ["Tempo"],
                },
            ],
        },
    ).encode()

    asyncio.run(service.create(
        workspace_id="ws-1",
        owner_id="user-1",
        workspace_slug="acme",
        title="Exam objectives",
        source={
            "id": "src-objectives",
            "slug": "official-exam-objectives",
            "status": "awaiting_file",
            "source_kind": "document",
        },
        raw_notes="",
        filename="objectives.json",
        content_type="application/json",
        content=content,
        storage=_Storage(),
    ))

    assert projects.created is not None
    assert projects.created["source_id"] == "src-objectives"
    assert wiki.inserted[0]["evidence"] == [{"source_id": "src-objectives"}]
    assert projects.quizzes[0]["source_id"] == "src-objectives"
