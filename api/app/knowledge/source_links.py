"""Resolve a knowledge-item source name to an Arsenal source id."""

from __future__ import annotations

from typing import Any


class SourceLinkError(ValueError):
    """A named source is missing or matches more than one Arsenal source."""


def source_display_name(source: dict[str, Any]) -> str:
    """Foundry label: display_name, otherwise the filename stem."""
    meta = source.get("source_metadata")
    if isinstance(meta, dict):
        display = meta.get("display_name")
        if isinstance(display, str) and display.strip():
            return display.strip()
    filename = str(source.get("filename") or "").strip()
    if "." in filename:
        return filename.rsplit(".", 1)[0]
    return filename or "Untitled source"


def normalize_source_name(value: str | None) -> str:
    return " ".join((value or "").split()).casefold()


def resolve_named_source(name: str, catalog: list[dict[str, Any]]) -> str:
    """Return the one source id whose Foundry label matches ``name``."""
    wanted = normalize_source_name(name)
    matches = [
        source
        for source in catalog
        if str(source.get("id") or "").strip()
        and normalize_source_name(source_display_name(source)) == wanted
    ]
    ids = list(dict.fromkeys(str(source["id"]) for source in matches))
    if not ids:
        raise SourceLinkError(f"No source named {name}.")
    if len(ids) > 1:
        raise SourceLinkError(f"More than one source is named {name}.")
    return ids[0]


def bind_note_sources(
    notes: Any,
    catalog: list[dict[str, Any]] | None,
) -> None:
    """Stamp each named item with the matching source id, or raise."""
    rows = catalog or []
    for entry in notes.entries:
        name = str(entry.get("source") or "").strip()
        if name:
            entry["source_id"] = resolve_named_source(name, rows)
    for question in notes.questions:
        name = str(question.get("source") or "").strip()
        if name:
            question["source_id"] = resolve_named_source(name, rows)


def linked_source_id(entry: dict[str, Any], fallback: str | None = None) -> str | None:
    """Source UUID stored on a wiki row, else the upload home."""
    origin = entry.get("origin") if isinstance(entry.get("origin"), dict) else {}
    origin_id = str(origin.get("source_id") or "").strip()
    if origin_id:
        return origin_id
    evidence = entry.get("evidence")
    if isinstance(evidence, list):
        for record in evidence:
            if not isinstance(record, dict):
                continue
            evidence_id = str(record.get("source_id") or "").strip()
            if evidence_id:
                return evidence_id
    fallback_id = str(fallback or "").strip()
    return fallback_id or None
