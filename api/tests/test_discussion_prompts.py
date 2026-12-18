import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.models.assistant import (
    AssistantChatRequest,
    AssistantMessage,
    CreateDiscussionThreadRequest,
    DiscussionThreadDetailResponse,
    EloCheck,
    SendDiscussionMessageRequest,
    UpdateDiscussionThreadRequest,
)
from app.models.auth import CurrentUser
from app.models.wiki_entry import redact_elo_definitions
from app.models.workspace import WorkspaceResponse
from app.routers.assistant import (
    create_discussion_thread,
    send_discussion_message,
    update_discussion_thread,
)
from app.services.assistant import (
    SYSTEM_PROMPTS,
    AssistantService,
    discussion_history,
    elo_check_for_entry,
    resolve_discussion_submode,
    short_thread_title,
)
from app.services.discussion_scope import SOURCE_DOES_NOT_COVER
from app.services.retrieval import RetrievedChunk


class _Unused:
    pass


def test_tbs_prompt_teaches_from_the_source() -> None:
    prompt = SYSTEM_PROMPTS["discussion:tbs"]

    assert "second lieutenant at The Basic School" in prompt
    assert "Answer ONLY from the SOURCE MATERIAL" in prompt
    assert "Do not invent facts, examples, or doctrine" in prompt
    assert "Ask one question" in prompt
    assert "Do not withhold the answer" in prompt


def test_discussion_defaults_to_the_tbs_instruction() -> None:
    assert CreateDiscussionThreadRequest(title="Patrol base").submode == "tbs"

    service = AssistantService(retrieval=_Unused(), assessments=_Unused())
    prompt = service._system_prompt(AssistantChatRequest(mode="discussion", messages=[]))

    assert prompt == SYSTEM_PROMPTS["discussion:tbs"]


def test_student_wiki_payload_hides_elo_answers() -> None:
    rows = redact_elo_definitions(
        [
            {
                "id": "elo-1",
                "entry_kind": "elo",
                "preferred_label": "Explain the commission.",
                "definition": "A commission is a grant of authority.",
            },
            {
                "id": "term-1",
                "entry_kind": "term",
                "preferred_label": "Commission",
                "definition": "A grant of authority.",
            },
        ]
    )

    assert rows[0]["preferred_label"] == "Explain the commission."
    assert rows[0]["definition"] == ""
    assert rows[1]["definition"] == "A grant of authority."


def test_elo_check_stays_out_of_message_history() -> None:
    answer = "A commission is a grant of authority."
    question = "Explain the commission."
    messages = [
        AssistantMessage(role="assistant", content=question),
        AssistantMessage(role="user", content="It is a grant."),
    ]
    request = AssistantChatRequest(mode="discussion", messages=messages)
    service = AssistantService(retrieval=_Unused(), assessments=_Unused())
    check = EloCheck(question=question, answer=answer)

    prompt = service._system_prompt(request, check)
    history = discussion_history(messages, "SOURCE MATERIAL:\n[1] (Commission) A grant.")

    assert "substantially the same" in prompt
    assert answer in prompt
    assert all(answer not in turn["content"] for turn in history)


def test_elo_check_still_runs_when_retrieval_is_empty() -> None:
    answer = "A commission is a grant of authority."
    seen: dict[str, object] = {}

    class Retrieval:
        async def retrieve(self, *_args: object, **_kwargs: object) -> list[object]:
            return []

    class OpenAI:
        def complete_text(self, **kwargs: object) -> SimpleNamespace:
            seen["system_prompt"] = kwargs["system_prompt"]
            seen["messages"] = kwargs["messages"]
            return SimpleNamespace(content={"text": "That matches."})

    service = AssistantService(
        retrieval=Retrieval(),  # type: ignore[arg-type]
        assessments=_Unused(),
        openai_client=OpenAI(),  # type: ignore[arg-type]
    )
    request = AssistantChatRequest(
        mode="discussion",
        messages=[AssistantMessage(role="user", content="A grant of authority.")],
    )

    asyncio.run(
        service.chat(
            request,
            "ws-1",
            EloCheck(question="Explain the commission.", answer=answer),
        )
    )

    assert answer in str(seen["system_prompt"])
    assert all(answer not in str(turn) for turn in seen["messages"])  # type: ignore[union-attr]


def test_source_profile_answers_when_retrieval_is_empty() -> None:
    seen: dict[str, object] = {}

    class Retrieval:
        async def retrieve(self, *_args: object, **_kwargs: object) -> list[object]:
            return []

    class OpenAI:
        def complete_text(self, **kwargs: object) -> SimpleNamespace:
            seen["messages"] = kwargs["messages"]
            return SimpleNamespace(content={"text": "Security+ is a certification."})

    service = AssistantService(
        retrieval=Retrieval(),  # type: ignore[arg-type]
        assessments=_Unused(),
        openai_client=OpenAI(),  # type: ignore[arg-type]
    )
    profile = "Title: CompTIA Security+ Study Guide\nScope: Security+ domains."

    response = asyncio.run(
        service.chat(
            AssistantChatRequest(
                mode="discussion",
                submode="socratic",
                messages=[AssistantMessage(role="user", content="What is the Security+")],
            ),
            "ws-1",
            source_profile=profile,
        )
    )

    assert response.answer == "Security+ is a certification."
    assert response.grounded is True
    assert response.citations == []
    assert "CompTIA Security+ Study Guide" in str(seen["messages"])


def test_source_profile_joins_retrieved_passages() -> None:
    seen: dict[str, object] = {}
    chunk = RetrievedChunk(
        kind="segment",
        label="Chapter 1",
        text="A threat is a potential danger to an asset.",
        similarity=0.8,
    )

    class Retrieval:
        async def retrieve(self, *_args: object, **_kwargs: object) -> list[RetrievedChunk]:
            return [chunk]

    class OpenAI:
        def complete_text(self, **kwargs: object) -> SimpleNamespace:
            seen["messages"] = kwargs["messages"]
            return SimpleNamespace(content={"text": "A threat endangers an asset. [1]"})

    service = AssistantService(
        retrieval=Retrieval(),  # type: ignore[arg-type]
        assessments=_Unused(),
        openai_client=OpenAI(),  # type: ignore[arg-type]
    )

    response = asyncio.run(
        service.chat(
            AssistantChatRequest(
                mode="discussion",
                messages=[AssistantMessage(role="user", content="What is a threat?")],
            ),
            "ws-1",
            source_profile="Title: CompTIA Security+ Study Guide",
        )
    )

    material = str(seen["messages"])
    assert "SOURCE PROFILE:" in material
    assert "CompTIA Security+ Study Guide" in material
    assert "potential danger" in material
    assert response.citations[0].label == "Chapter 1"
    assert response.grounded is True


def test_empty_retrieval_without_a_profile_does_not_call_the_model() -> None:
    class Retrieval:
        async def retrieve(self, *_args: object, **_kwargs: object) -> list[object]:
            return []

    class OpenAI:
        def complete_text(self, **_kwargs: object) -> SimpleNamespace:
            raise AssertionError("The model should not be called.")

    service = AssistantService(
        retrieval=Retrieval(),  # type: ignore[arg-type]
        assessments=_Unused(),
        openai_client=OpenAI(),  # type: ignore[arg-type]
    )

    response = asyncio.run(
        service.chat(
            AssistantChatRequest(
                mode="discussion",
                messages=[AssistantMessage(role="user", content="What is the Security+")],
            ),
            "ws-1",
        )
    )

    assert response.grounded is False
    assert "couldn't find anything" in response.answer


class _Threads:
    def __init__(self) -> None:
        self.created: dict[str, object] | None = None
        self.messages: list[dict[str, object]] = []

    async def create_thread(self, payload: dict[str, object]) -> dict[str, object]:
        self.created = payload
        return {
            "id": "thread-1",
            "created_at": "2026-10-28T00:00:00Z",
            "updated_at": "2026-10-28T00:00:00Z",
            **payload,
        }

    async def append_message(self, payload: dict[str, object]) -> dict[str, object]:
        row = {
            "id": f"msg-{len(self.messages) + 1}",
            "created_at": "2026-10-28T00:00:00Z",
            "citations": [],
            **payload,
        }
        self.messages.append(row)
        return row

    async def touch_thread(self, thread_id: str, workspace_id: str, user_id: str) -> None:
        return None


class _Wiki:
    def __init__(self, row: dict[str, object] | None) -> None:
        self.row = row

    async def get_for_workspace(self, wiki_entry_id: str, workspace_id: str) -> dict[str, object] | None:
        row = self.row
        if row is None or row.get("id") != wiki_entry_id or row.get("workspace_id") != workspace_id:
            return None
        return row


def _workspace(name: str = "The Basic School") -> WorkspaceResponse:
    now = datetime.now(UTC)
    return WorkspaceResponse(
        id="ws-1",
        owner_id="owner-1",
        name=name,
        slug="the-basic-school" if name == "The Basic School" else "personal-notes",
        description=None,
        status="active",
        created_at=now,
        updated_at=now,
    )


def _user() -> CurrentUser:
    return CurrentUser(id="student-1", email="s@example.com", role="student")


def _academics() -> CurrentUser:
    return CurrentUser(id="admin-1", email="a@example.com", role="admin")


def test_thread_title_keeps_five_words() -> None:
    question = (
        "Explain the obligations of loyal subordination and how junior "
        "officers maintain forthright dialogue with superiors."
    )

    assert short_thread_title(question) == "Explain the obligations of loyal"
    assert short_thread_title("Patrol base") == "Patrol base"
    assert short_thread_title("  Explain the commission.  ") == "Explain the commission"

    entry = {
        "id": "elo-1",
        "workspace_id": "ws-1",
        "entry_kind": "elo",
        "status": "canonical",
        "preferred_label": question,
        "definition": "A commission is a grant of authority.",
    }
    threads = _Threads()

    detail = asyncio.run(
        create_discussion_thread(
            CreateDiscussionThreadRequest(title=question, wiki_entry_id="elo-1"),
            _workspace(),
            _user(),
            threads,  # type: ignore[arg-type]
            _Wiki(entry),  # type: ignore[arg-type]
            _RecordingAssistant(),  # type: ignore[arg-type]
        )
    )

    assert threads.created is not None
    assert threads.created["title"] == "Explain the obligations of loyal"
    assert detail.title == "Explain the obligations of loyal"
    assert detail.messages[0].content == question


def test_elo_thread_opens_with_the_students_question() -> None:
    entry = {
        "id": "elo-1",
        "workspace_id": "ws-1",
        "entry_kind": "elo",
        "status": "canonical",
        "preferred_label": "Explain the commission.",
        "definition": "A commission is a grant of authority.",
    }
    threads = _Threads()
    assistant = _RecordingAssistant()

    detail = asyncio.run(
        create_discussion_thread(
            CreateDiscussionThreadRequest(title="Explain the commission.", wiki_entry_id="elo-1"),
            _workspace(),
            _user(),
            threads,  # type: ignore[arg-type]
            _Wiki(entry),  # type: ignore[arg-type]
            assistant,  # type: ignore[arg-type]
        )
    )

    assert threads.created is not None
    assert threads.created["wiki_entry_id"] == "elo-1"
    assert [message.role for message in detail.messages] == ["user", "assistant"]
    assert detail.messages[0].content == "Explain the commission."
    assert "grant of authority" not in detail.messages[0].content
    assert assistant.check is None
    assert assistant.messages[0].role == "user"
    assert detail.messages[1].content == "Name the missing part."


def test_non_elo_cannot_open_a_checked_discussion() -> None:
    entry = {
        "id": "term-1",
        "workspace_id": "ws-1",
        "entry_kind": "term",
        "status": "canonical",
        "preferred_label": "Commission",
        "definition": "A grant of authority.",
    }

    with pytest.raises(HTTPException) as raised:
        asyncio.run(
            create_discussion_thread(
                CreateDiscussionThreadRequest(title="Commission", wiki_entry_id="term-1"),
                _workspace(),
                _user(),
                _Threads(),  # type: ignore[arg-type]
                _Wiki(entry),  # type: ignore[arg-type]
                _RecordingAssistant(),  # type: ignore[arg-type]
            )
        )

    assert raised.value.status_code == 422
    assert elo_check_for_entry(entry) is None


class _RecordingAssistant:
    def __init__(self) -> None:
        self.check: EloCheck | None = None
        self.messages: list[AssistantMessage] = []
        self.submode: str | None = None
        self.source_profile: str | None = None
        self.source_ids: list[str] | None = None
        self.phase: str | None = None

    async def chat(
        self,
        request: AssistantChatRequest,
        workspace_id: str,
        elo_check: EloCheck | None = None,
        phase: str | None = None,
        *,
        source_profile: str | None = None,
    ) -> SimpleNamespace:
        self.check = elo_check
        self.messages = request.messages
        self.submode = request.submode
        self.source_profile = source_profile
        self.source_ids = request.source_ids
        self.phase = phase
        return SimpleNamespace(answer="Name the missing part.", grounded=False, citations=[])


class _MessageThreads:
    def __init__(self, thread: dict[str, object]) -> None:
        self.thread = thread
        self.appended: list[dict[str, object]] = []

    async def get_thread(self, thread_id: str, workspace_id: str, user_id: str) -> dict[str, object]:
        return self.thread

    async def list_messages(self, thread_id: str) -> list[dict[str, str]]:
        return [{"role": "assistant", "content": "Explain the commission."}]

    async def append_message(self, payload: dict[str, object]) -> dict[str, object]:
        row = {"id": f"m{len(self.appended)}", "created_at": "2026-10-28T00:00:00Z", **payload}
        self.appended.append(row)
        return row

    async def touch_thread(self, thread_id: str, workspace_id: str, user_id: str) -> None:
        return None


def test_reply_is_checked_against_the_stored_answer() -> None:
    answer = "A commission is a grant of authority."
    assistant = _RecordingAssistant()
    thread = {
        "id": "thread-1",
        "workspace_id": "ws-1",
        "title": "Explain the commission.",
        "submode": "tbs",
        "source_id": None,
        "lesson_id": None,
        "wiki_entry_id": "elo-1",
        "created_at": "2026-10-28T00:00:00Z",
        "updated_at": "2026-10-28T00:00:00Z",
    }

    asyncio.run(
        send_discussion_message(
            "thread-1",
            SendDiscussionMessageRequest(content="It is a grant."),
            _workspace(),
            _user(),
            _MessageThreads(thread),  # type: ignore[arg-type]
            assistant,  # type: ignore[arg-type]
            _Wiki(
                {
                    "id": "elo-1",
                    "workspace_id": "ws-1",
                    "entry_kind": "elo",
                    "status": "canonical",
                    "preferred_label": "Explain the commission.",
                    "definition": answer,
                }
            ),  # type: ignore[arg-type]
        )
    )

    assert assistant.check is not None
    assert assistant.check.answer == answer
    assert all(answer not in message.content for message in assistant.messages)


def test_discussion_style_follows_the_workspace() -> None:
    assert (
        resolve_discussion_submode("The Basic School", academics=True, requested="euclidean")
        == "tbs"
    )
    assert resolve_discussion_submode("Personal notes", academics=False, requested=None) == "socratic"
    assert resolve_discussion_submode("Personal notes", academics=True, requested="tbs") == "socratic"
    assert (
        resolve_discussion_submode("Personal notes", academics=True, requested="euclidean")
        == "euclidean"
    )
    assert (
        resolve_discussion_submode("Personal notes", academics=False, requested="euclidean")
        == "socratic"
    )


def test_other_workspaces_store_socratic_when_no_style_is_chosen() -> None:
    threads = _Threads()

    asyncio.run(
        create_discussion_thread(
            CreateDiscussionThreadRequest(title="Security plus"),
            _workspace("Personal notes"),
            _user(),
            threads,  # type: ignore[arg-type]
            _Wiki(None),  # type: ignore[arg-type]
            _RecordingAssistant(),  # type: ignore[arg-type]
        )
    )

    assert threads.created is not None
    assert threads.created["submode"] == "socratic"


def test_tbs_request_outside_the_platoon_is_stored_as_socratic() -> None:
    threads = _Threads()

    asyncio.run(
        create_discussion_thread(
            CreateDiscussionThreadRequest(title="Security plus", submode="tbs"),
            _workspace("Personal notes"),
            _academics(),
            threads,  # type: ignore[arg-type]
            _Wiki(None),  # type: ignore[arg-type]
            _RecordingAssistant(),  # type: ignore[arg-type]
        )
    )

    assert threads.created is not None
    assert threads.created["submode"] == "socratic"


def test_the_basic_school_forces_tbs_even_when_euclidean_is_requested() -> None:
    threads = _Threads()

    asyncio.run(
        create_discussion_thread(
            CreateDiscussionThreadRequest(title="Patrol base", submode="euclidean"),
            _workspace(),
            _academics(),
            threads,  # type: ignore[arg-type]
            _Wiki(None),  # type: ignore[arg-type]
            _RecordingAssistant(),  # type: ignore[arg-type]
        )
    )

    assert threads.created is not None
    assert threads.created["submode"] == "tbs"


def test_reply_outside_the_platoon_answers_in_socratic_when_stored_as_tbs() -> None:
    assistant = _RecordingAssistant()
    thread = {
        "id": "thread-1",
        "workspace_id": "ws-1",
        "title": "Security plus",
        "submode": "tbs",
        "source_id": None,
        "lesson_id": None,
        "wiki_entry_id": None,
        "created_at": "2026-10-28T00:00:00Z",
        "updated_at": "2026-10-28T00:00:00Z",
    }

    asyncio.run(
        send_discussion_message(
            "thread-1",
            SendDiscussionMessageRequest(content="What is a control?"),
            _workspace("Personal notes"),
            _academics(),
            _MessageThreads(thread),  # type: ignore[arg-type]
            assistant,  # type: ignore[arg-type]
            _Wiki(None),  # type: ignore[arg-type]
        )
    )

    assert assistant.submode == "socratic"


class _StyleThreads:
    def __init__(self) -> None:
        self.payload: dict[str, object] | None = None

    async def get_thread(self, thread_id: str, workspace_id: str, user_id: str) -> dict[str, object]:
        return {
            "id": thread_id,
            "workspace_id": workspace_id,
            "title": "Security plus",
            "submode": "socratic",
            "source_id": None,
            "lesson_id": None,
            "wiki_entry_id": None,
            "created_at": "2026-10-28T00:00:00Z",
            "updated_at": "2026-10-28T00:00:00Z",
        }

    async def update_thread(
        self,
        thread_id: str,
        workspace_id: str,
        user_id: str,
        payload: dict[str, object],
    ) -> dict[str, object]:
        self.payload = payload
        current = await self.get_thread(thread_id, workspace_id, user_id)
        return {**current, **payload}


def test_academics_can_switch_a_thread_to_euclidean() -> None:
    threads = _StyleThreads()

    updated = asyncio.run(
        update_discussion_thread(
            "thread-1",
            UpdateDiscussionThreadRequest(submode="euclidean"),
            _workspace("Personal notes"),
            _academics(),
            threads,  # type: ignore[arg-type]
        )
    )

    assert updated.submode == "euclidean"
    assert threads.payload == {"submode": "euclidean"}


def test_tbs_style_is_rejected_outside_the_platoon() -> None:
    with pytest.raises(HTTPException) as raised:
        asyncio.run(
            update_discussion_thread(
                "thread-1",
                UpdateDiscussionThreadRequest(submode="tbs"),
                _workspace("Personal notes"),
                _academics(),
                _StyleThreads(),  # type: ignore[arg-type]
            )
        )

    assert raised.value.status_code == 422
    assert raised.value.detail == "TBS discussions are only available in The Basic School."


class _Sources:
    def __init__(self, row: dict[str, object] | None) -> None:
        self.row = row

    async def get_for_workspace(
        self,
        source_id: str,
        workspace_id: str,
        owner_id: str,
    ) -> dict[str, object] | None:
        row = self.row
        if row is None or row.get("id") != source_id:
            return None
        if row.get("workspace_id") != workspace_id or row.get("owner_id") != owner_id:
            return None
        return row


def _security_source() -> dict[str, object]:
    return {
        "id": "src-1",
        "workspace_id": "ws-1",
        "owner_id": "owner-1",
        "source_metadata": {
            "research": {
                "researched_at": "2026-10-28T00:00:00Z",
                "title": "CompTIA Security+ Study Guide",
                "purpose": "Prepare candidates for the CompTIA Security+ exam.",
                "scope": "Threats, architecture, and operations for Security+.",
                "abstract": "Chapter 1 introduces the Security+ domains.",
            }
        },
    }


def _open_thread(
    *,
    question: str,
    source_id: str | None,
    source: dict[str, object] | None,
    fits: bool | None = None,
    scope_review: object | None = None,
    seed_prompt: str | None = None,
) -> tuple[DiscussionThreadDetailResponse, _RecordingAssistant]:
    assistant = _RecordingAssistant()

    def allow(*, system_prompt: str, user_prompt: str) -> SimpleNamespace:
        return SimpleNamespace(content={"fits": fits is True})

    detail = asyncio.run(
        create_discussion_thread(
            CreateDiscussionThreadRequest(
                title=question,
                source_id=source_id,
                opening_question=None if seed_prompt else question,
                seed_prompt=seed_prompt,
            ),
            _workspace(),
            _user(),
            _Threads(),  # type: ignore[arg-type]
            _Wiki(None),  # type: ignore[arg-type]
            assistant,  # type: ignore[arg-type]
            None,
            _Sources(source),  # type: ignore[arg-type]
            scope_review if scope_review is not None else allow,  # type: ignore[arg-type]
        )
    )
    return detail, assistant


def test_opening_question_is_answered_when_it_fits_the_source() -> None:
    question = "What is the Security+"
    seen: dict[str, str] = {}

    def complete(*, system_prompt: str, user_prompt: str) -> SimpleNamespace:
        seen["user"] = user_prompt
        return SimpleNamespace(content={"fits": True})

    detail, assistant = _open_thread(
        question=question,
        source_id="src-1",
        source=_security_source(),
        scope_review=complete,
    )

    assert [message.role for message in detail.messages] == ["user", "assistant"]
    assert detail.messages[0].content == question
    assert detail.messages[1].content == "Name the missing part."
    assert detail.title == question
    assert "What is the Security+" in seen["user"]
    assert "CompTIA Security+ Study Guide" in seen["user"]
    assert assistant.source_profile is not None
    assert "Security+" in assistant.source_profile
    assert assistant.messages[0].content == question


def test_long_opening_question_stays_in_the_transcript() -> None:
    question = (
        "What is the Security+ certification and how does chapter one "
        "define a threat actor in practice"
    )

    detail, _assistant = _open_thread(
        question=question,
        source_id="src-1",
        source=_security_source(),
        fits=True,
    )

    assert detail.messages[0].content == question
    assert detail.title == "What is the Security+ certification"


def test_opening_question_stays_visible_when_it_does_not_fit() -> None:
    question = "What is the capital of France?"

    detail, assistant = _open_thread(
        question=question,
        source_id="src-1",
        source=_security_source(),
        fits=False,
    )

    assert detail.messages[0].content == question
    assert detail.messages[1].content == SOURCE_DOES_NOT_COVER
    assert assistant.messages == []


def test_opening_question_stays_visible_when_research_is_missing() -> None:
    source = _security_source()
    source["source_metadata"] = {"research": {"title": "Sybex Chapter 1"}}

    detail, assistant = _open_thread(
        question="What is the Security+",
        source_id="src-1",
        source=source,
        fits=True,
    )

    assert detail.messages[0].role == "user"
    assert detail.messages[1].content == SOURCE_DOES_NOT_COVER
    assert assistant.messages == []


class _PhaseSources:
    """Catalog that honors workspace, owner, and phase the way SourceRepository does."""

    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    async def list_for_workspace(
        self,
        workspace_id: str,
        owner_id: str,
        *,
        phase: str | None = None,
    ) -> list[dict[str, str]]:
        self.calls.append(
            {"workspace_id": workspace_id, "owner_id": owner_id, "phase": phase}
        )
        rows = [
            _source_row("src-war", phase="II"),
            _source_row("src-afo", phase="II"),
            _source_row("src-notes", phase="II", source_kind="structured_data"),
            _source_row("src-phase-i", phase="I"),
            _source_row("src-other-ws", phase="II", workspace_id="ws-9"),
        ]
        return [
            row
            for row in rows
            if row["workspace_id"] == workspace_id
            and row["owner_id"] == owner_id
            and (phase is None or row["phase"] == phase)
        ]


def _source_row(
    source_id: str,
    *,
    phase: str,
    source_kind: str = "document",
    workspace_id: str = "ws-1",
) -> dict[str, str]:
    return {
        "id": source_id,
        "phase": phase,
        "source_kind": source_kind,
        "workspace_id": workspace_id,
        "owner_id": "owner-1",
    }


def test_all_sources_opening_searches_documents_in_the_phase() -> None:
    catalog = _PhaseSources()
    assistant = _RecordingAssistant()
    threads = _Threads()

    def refuse(*, system_prompt: str, user_prompt: str) -> SimpleNamespace:
        raise AssertionError("all sources does not check one profile")

    detail = asyncio.run(
        create_discussion_thread(
            CreateDiscussionThreadRequest(
                title="What is a patrol base",
                source_id="src-phase-i",
                all_sources=True,
                opening_question="What is a patrol base",
            ),
            _workspace(),
            _user(),
            threads,  # type: ignore[arg-type]
            _Wiki(None),  # type: ignore[arg-type]
            assistant,  # type: ignore[arg-type]
            "II",
            catalog,  # type: ignore[arg-type]
            refuse,
        )
    )

    assert threads.created is not None
    assert threads.created["all_sources"] is True
    assert threads.created["source_id"] is None
    assert detail.all_sources is True
    assert detail.source_id is None
    assert detail.messages[1].content == "Name the missing part."
    assert assistant.source_profile is None
    assert assistant.source_ids == ["src-war", "src-afo"]
    assert assistant.phase == "II"
    assert catalog.calls == [{"workspace_id": "ws-1", "owner_id": "owner-1", "phase": "II"}]


def test_all_sources_reply_keeps_the_phase_list() -> None:
    catalog = _PhaseSources()
    assistant = _RecordingAssistant()
    thread = {
        "id": "thread-1",
        "workspace_id": "ws-1",
        "title": "Patrol base",
        "submode": "tbs",
        "source_id": None,
        "all_sources": True,
        "lesson_id": None,
        "wiki_entry_id": None,
        "phase": "II",
        "created_at": "2026-10-28T00:00:00Z",
        "updated_at": "2026-10-28T00:00:00Z",
    }

    asyncio.run(
        send_discussion_message(
            "thread-1",
            SendDiscussionMessageRequest(content="What is a patrol base?"),
            _workspace(),
            _user(),
            _MessageThreads(thread),  # type: ignore[arg-type]
            assistant,  # type: ignore[arg-type]
            _Wiki(None),  # type: ignore[arg-type]
            sources=catalog,  # type: ignore[arg-type]
        )
    )

    assert assistant.source_ids == ["src-war", "src-afo"]
    assert assistant.phase == "II"
    assert "src-phase-i" not in (assistant.source_ids or [])


def test_opening_question_stays_visible_without_a_source() -> None:
    detail, assistant = _open_thread(
        question="What is the Security+",
        source_id=None,
        source=None,
        fits=True,
    )

    assert detail.messages[0].content == "What is the Security+"
    assert detail.messages[1].content == SOURCE_DOES_NOT_COVER
    assert assistant.messages == []


def test_opening_question_stays_visible_when_the_check_fails() -> None:
    def explode(*, system_prompt: str, user_prompt: str) -> SimpleNamespace:
        raise RuntimeError("scope check down")

    detail, assistant = _open_thread(
        question="What is the Security+",
        source_id="src-1",
        source=_security_source(),
        scope_review=explode,
    )

    assert detail.messages[0].content == "What is the Security+"
    assert detail.messages[1].content == SOURCE_DOES_NOT_COVER
    assert assistant.messages == []


def test_class_seed_stays_a_tutor_welcome() -> None:
    detail, assistant = _open_thread(
        question="Security fundamentals",
        source_id="src-1",
        source=_security_source(),
        seed_prompt="This class covers threats. Ask about an objective.",
    )

    assert [message.role for message in detail.messages] == ["assistant"]
    assert detail.messages[0].content == "This class covers threats. Ask about an objective."
    assert assistant.messages == []
