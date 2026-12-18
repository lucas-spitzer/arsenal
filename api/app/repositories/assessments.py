from typing import Any

from app.phase import phase_filter
from app.postgrest_filters import PostgrestFilterError, canonical_uuids
from app.services.supabase_rest import SupabaseRestClient


class AssessmentIdError(ValueError):
    """A caller sent an assessment id that is not a UUID."""


def uuid_ids(ids: list[str]) -> list[str]:
    """Canonical UUID strings. Rejects anything that could change a PostgREST filter."""
    try:
        return canonical_uuids(ids)
    except PostgrestFilterError as exc:
        raise AssessmentIdError("Assessment id must be a UUID.") from exc


class AssessmentRepository:
    def __init__(self, db: SupabaseRestClient) -> None:
        self.db = db

    async def list_flashcards(
        self,
        workspace_id: str,
        *,
        phase: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        return await self.db.select_many(
            "flashcards",
            filters={"workspace_id": f"eq.{workspace_id}", **phase_filter(phase)},
            order="created_at.desc",
            limit=limit,
            offset=offset,
        )

    async def get_flashcard(
        self,
        flashcard_id: str,
        workspace_id: str,
    ) -> dict[str, Any] | None:
        return await self.db.select_one(
            "flashcards",
            filters={
                "id": f"eq.{flashcard_id}",
                "workspace_id": f"eq.{workspace_id}",
            },
        )

    async def insert_quizzes(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not rows:
            return []
        return await self.db.insert("quizzes", rows)

    async def list_quizzes(
        self,
        workspace_id: str,
        *,
        phase: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        return await self.db.select_many(
            "quizzes",
            filters={"workspace_id": f"eq.{workspace_id}", **phase_filter(phase)},
            order="created_at.desc",
            limit=limit,
            offset=offset,
        )

    async def list_quizzes_by_ids(
        self,
        workspace_id: str,
        quiz_ids: list[str],
    ) -> list[dict[str, Any]]:
        if not quiz_ids:
            return []
        safe_ids = uuid_ids(quiz_ids)
        return await self.db.select_many(
            "quizzes",
            filters={
                "workspace_id": f"eq.{workspace_id}",
                "id": f"in.({','.join(safe_ids)})",
            },
        )

    async def list_visuals_by_ids(
        self,
        table: str,
        workspace_id: str,
        ids: list[str],
    ) -> list[dict[str, Any]]:
        if table not in {"flashcards", "quizzes", "scenarios"} or not ids:
            return []
        safe_ids = uuid_ids(ids)
        return await self.db.select_many(
            table,
            filters={
                "workspace_id": f"eq.{workspace_id}",
                "id": f"in.({','.join(safe_ids)})",
            },
            columns="id,visual",
            limit=len(ids),
        )

    async def get_quiz(
        self,
        quiz_id: str,
        workspace_id: str,
    ) -> dict[str, Any] | None:
        return await self.db.select_one(
            "quizzes",
            filters={
                "id": f"eq.{quiz_id}",
                "workspace_id": f"eq.{workspace_id}",
            },
        )

    async def update_quiz(
        self,
        quiz_id: str,
        workspace_id: str,
        changes: dict[str, Any],
    ) -> dict[str, Any] | None:
        rows = await self.db.update(
            "quizzes",
            filters={
                "id": f"eq.{quiz_id}",
                "workspace_id": f"eq.{workspace_id}",
            },
            payload=changes,
        )
        return rows[0] if rows else None

    async def delete_quiz(self, quiz_id: str, workspace_id: str) -> None:
        await self.db.delete(
            "quizzes",
            filters={
                "id": f"eq.{quiz_id}",
                "workspace_id": f"eq.{workspace_id}",
            },
        )

    async def list_scenarios(
        self,
        workspace_id: str,
        *,
        phase: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        return await self.db.select_many(
            "scenarios",
            filters={"workspace_id": f"eq.{workspace_id}", **phase_filter(phase)},
            order="created_at.desc",
            limit=limit,
            offset=offset,
        )

    async def get_scenario(
        self,
        scenario_id: str,
        workspace_id: str,
    ) -> dict[str, Any] | None:
        return await self.db.select_one(
            "scenarios",
            filters={
                "id": f"eq.{scenario_id}",
                "workspace_id": f"eq.{workspace_id}",
            },
        )

    async def get_flashcard_by_id(self, flashcard_id: str) -> dict[str, Any] | None:
        return await self.db.select_one(
            "flashcards",
            filters={"id": f"eq.{flashcard_id}"},
        )

    async def get_quiz_by_id(self, quiz_id: str) -> dict[str, Any] | None:
        return await self.db.select_one(
            "quizzes",
            filters={"id": f"eq.{quiz_id}"},
        )

    async def get_scenario_by_id(self, scenario_id: str) -> dict[str, Any] | None:
        return await self.db.select_one(
            "scenarios",
            filters={"id": f"eq.{scenario_id}"},
        )

    async def get_flashcard_for_owner(
        self,
        flashcard_id: str,
        owner_id: str,
    ) -> dict[str, Any] | None:
        row = await self.db.select_one("flashcards", filters={"id": f"eq.{flashcard_id}"})
        if not row:
            return None
        return await self._verify_workspace_owner(row["workspace_id"], owner_id, row)

    async def get_quiz_for_owner(
        self,
        quiz_id: str,
        owner_id: str,
    ) -> dict[str, Any] | None:
        row = await self.db.select_one("quizzes", filters={"id": f"eq.{quiz_id}"})
        if not row:
            return None
        return await self._verify_workspace_owner(row["workspace_id"], owner_id, row)

    async def get_scenario_for_owner(
        self,
        scenario_id: str,
        owner_id: str,
    ) -> dict[str, Any] | None:
        row = await self.db.select_one("scenarios", filters={"id": f"eq.{scenario_id}"})
        if not row:
            return None
        return await self._verify_workspace_owner(row["workspace_id"], owner_id, row)

    async def _verify_workspace_owner(
        self,
        workspace_id: str,
        owner_id: str,
        row: dict[str, Any],
    ) -> dict[str, Any] | None:
        workspace = await self.db.select_one(
            "workspaces",
            filters={
                "id": f"eq.{workspace_id}",
                "owner_id": f"eq.{owner_id}",
            },
            columns="id",
        )
        return row if workspace else None
