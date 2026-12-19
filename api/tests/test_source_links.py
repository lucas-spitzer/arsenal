import pytest

from app.knowledge.source_links import (
    SourceLinkError,
    resolve_named_source,
    source_display_name,
)


def test_display_name_prefers_metadata_then_filename_stem() -> None:
    assert source_display_name(
        {"filename": "warfighting.pdf", "source_metadata": {"display_name": "MCDP 1 Warfighting"}},
    ) == "MCDP 1 Warfighting"
    assert source_display_name({"filename": "warfighting.pdf", "source_metadata": {}}) == "warfighting"


def test_resolve_named_source_matches_case_and_spacing() -> None:
    catalog = [
        {
            "id": "src-1",
            "filename": "warfighting.pdf",
            "source_metadata": {"display_name": "MCDP 1 Warfighting"},
        },
    ]
    assert resolve_named_source("  mcdp  1   warfighting ", catalog) == "src-1"


def test_resolve_named_source_rejects_missing_and_duplicate_names() -> None:
    catalog = [
        {"id": "src-1", "filename": "one.pdf", "source_metadata": {"display_name": "Warfighting"}},
        {"id": "src-2", "filename": "two.pdf", "source_metadata": {"display_name": "Warfighting"}},
    ]
    with pytest.raises(SourceLinkError, match="No source named Missing"):
        resolve_named_source("Missing", catalog)
    with pytest.raises(SourceLinkError, match="More than one source is named Warfighting"):
        resolve_named_source("Warfighting", catalog)
