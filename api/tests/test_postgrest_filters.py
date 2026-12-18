import re
import uuid

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.mathesys.study_material.sanitize import sanitize_fragment
from app.postgrest_filters import (
    PostgrestFilterError,
    eq_email,
    eq_uuid,
    in_tokens,
    in_uuids,
    not_in_uuids,
)

_CORPUS = ("),or=(", "id.neq.", "\\", "\x00")
_HANDLER = re.compile(r"\son[a-z0-9_-]*\s*=", re.IGNORECASE)
_LETTERS = st.characters(whitelist_categories=("Ll", "Nd"))


@given(st.text(max_size=80))
@settings(max_examples=80, deadline=None)
def test_eq_uuid_is_canonical_or_rejected(raw: str) -> None:
    try:
        result = eq_uuid(raw)
    except PostgrestFilterError:
        return
    canonical = str(uuid.UUID(raw))
    assert result == f"eq.{canonical}"
    assert "," not in result
    assert "(" not in result
    assert ")" not in result


@given(st.lists(st.text(max_size=80), max_size=6))
@settings(max_examples=80, deadline=None)
def test_in_uuids_is_canonical_or_rejected(raws: list[str]) -> None:
    try:
        result = in_uuids(raws)
        kept = not_in_uuids(raws)
    except PostgrestFilterError:
        return
    canonical = ",".join(str(uuid.UUID(raw)) for raw in raws)
    assert result == f"in.({canonical})"
    assert kept == f"not.in.({canonical})"
    assert result.count("(") == 1
    assert result.count(")") == 1
    assert kept.count("(") == 1
    assert kept.count(")") == 1


@given(st.text(max_size=80))
@settings(max_examples=80, deadline=None)
def test_email_filter_punctuation_is_rejected(raw: str) -> None:
    if any(character in raw for character in ",() \t\r\n"):
        with pytest.raises(PostgrestFilterError):
            eq_email(raw)


@given(st.text(_LETTERS, min_size=1, max_size=12), st.text(_LETTERS, min_size=1, max_size=12))
@settings(max_examples=40, deadline=None)
def test_plain_email_round_trips(local: str, domain: str) -> None:
    email = f"{local}@{domain}.com"
    assert eq_email(email) == f"eq.{email}"


@pytest.mark.parametrize("raw", _CORPUS)
def test_corpus_cannot_change_a_filter(raw: str) -> None:
    with pytest.raises(PostgrestFilterError):
        eq_uuid(raw)
    with pytest.raises(PostgrestFilterError):
        in_uuids([raw])
    with pytest.raises(PostgrestFilterError):
        not_in_uuids([raw])
    with pytest.raises(PostgrestFilterError):
        eq_email(raw)


def test_item_type_list_stays_on_the_allowlist() -> None:
    allowed = frozenset({"flashcard", "question", "scenario"})
    assert in_tokens(["question", "scenario"], allowed=allowed) == "in.(question,scenario)"
    with pytest.raises(PostgrestFilterError):
        in_tokens(["question,or=(injected)"], allowed=allowed)


@given(st.text(max_size=240))
@settings(max_examples=60, deadline=None)
def test_sanitize_drops_active_markup(raw: str) -> None:
    cleaned = sanitize_fragment(raw)
    lowered = cleaned.lower()
    assert "<script" not in lowered
    assert "<iframe" not in lowered
    assert _HANDLER.search(cleaned) is None


def test_sanitize_strips_a_known_payload() -> None:
    cleaned = sanitize_fragment(
        "<p>Keep</p><script>alert(1)</script><iframe src='x'></iframe><b onclick='alert(1)'>x</b>"
    )
    assert "<script" not in cleaned.lower()
    assert "<iframe" not in cleaned.lower()
    assert _HANDLER.search(cleaned) is None
    assert "Keep" in cleaned
