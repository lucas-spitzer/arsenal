from types import SimpleNamespace

from app.services.discussion_scope import question_fits_source, research_profile


def _security_source() -> dict[str, object]:
    return {
        "source_metadata": {
            "research": {
                "researched_at": "2026-10-28T00:00:00Z",
                "title": "CompTIA Security+ Study Guide",
                "purpose": "Prepare candidates for the CompTIA Security+ exam.",
                "scope": "Threats, architecture, and operations for Security+.",
                "abstract": "Chapter 1 introduces the Security+ domains.",
            }
        }
    }


def test_research_profile_uses_the_finished_source_research_fields() -> None:
    profile = research_profile(_security_source())

    assert profile is not None
    assert "Title: CompTIA Security+ Study Guide" in profile
    assert "Purpose: Prepare candidates" in profile
    assert "Scope: Threats, architecture" in profile
    assert "Abstract: Chapter 1 introduces" in profile


def test_research_profile_requires_a_finished_run() -> None:
    assert research_profile(None) is None
    assert research_profile({"source_metadata": {}}) is None
    assert (
        research_profile(
            {
                "source_metadata": {
                    "research": {
                        "title": "CompTIA Security+ Study Guide",
                        "scope": "Security+ domains.",
                    }
                }
            }
        )
        is None
    )
    assert (
        research_profile(
            {"source_metadata": {"research": {"researched_at": "2026-10-28T00:00:00Z"}}}
        )
        is None
    )


def test_security_plus_question_fits_when_the_check_allows_it() -> None:
    seen: dict[str, str] = {}

    def complete(*, system_prompt: str, user_prompt: str) -> SimpleNamespace:
        seen["system"] = system_prompt
        seen["user"] = user_prompt
        return SimpleNamespace(content={"fits": True})

    profile = research_profile(_security_source())
    assert profile is not None

    assert question_fits_source("What is the Security+", profile, complete) is True
    assert "What is the Security+" in seen["user"]
    assert "CompTIA Security+ Study Guide" in seen["user"]
    assert "Do not answer the question." in seen["system"]


def test_question_does_not_fit_when_the_check_refuses() -> None:
    def complete(*, system_prompt: str, user_prompt: str) -> dict[str, bool]:
        return {"fits": False}

    profile = research_profile(_security_source())
    assert profile is not None
    assert question_fits_source("What is the capital of France?", profile, complete) is False


def test_question_does_not_fit_when_the_check_fails() -> None:
    def complete(*, system_prompt: str, user_prompt: str) -> dict[str, bool]:
        raise RuntimeError("down")

    profile = research_profile(_security_source())
    assert profile is not None
    assert question_fits_source("What is the Security+", profile, complete) is False
