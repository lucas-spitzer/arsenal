"""Chunk-from-structure: turn the Book model into ndr_segments + document_chapters.

In the new pipeline the chapter/section structure is already known before
chunking, so this single deterministic step produces both the NDR segments
(consumed by the Reader, retrieval, and wiki-authoring evidence linking) and
the document_chapters rows (consumed by Create EBook and QnGen's chapter
blueprint), taking over the chapter grouping that the removed
deconstruct-document step used to do via an LLM.

ndr_segments carry PLAIN text (markdown emphasis flattened) so they stay clean
for downstream LLM consumption; the markdown-faithful copy lives in the
persisted Structure artifact, which the Create EBook stage renders for
italics/bold.

Each top-level chapter becomes one document_chapters row (level 1) whose
segment_ids are, in order: the chapter-title heading, intro paragraphs, then for
each section its heading followed by its body paragraphs. That ordering lets the
existing chapter->audio/epub reconstruction recover the H1/H2 hierarchy.
"""
from __future__ import annotations

import re
import uuid
from typing import Any

from app.intellex.structuring.models import Book, Paragraph

_EMPH_RE = re.compile(r"\*{1,3}(.+?)\*{1,3}", re.DOTALL)
_SUP_TAG_RE = re.compile(r"<sup>.*?</sup>", re.IGNORECASE | re.DOTALL)
_TAG_RE = re.compile(r"</?[A-Za-z][^>]*>")
# A line-leading bullet. The space after the marker keeps *emphasis* and
# **strong** from being read as list items.
_LIST_MARKER_RE = re.compile(r"^[-+*•]\s+")


def list_items(md: str) -> list[str] | None:
    """Bodies of a markdown bullet list, or None when `md` is ordinary prose.

    Wrapped lines under a bullet stay with that item. Emphasis asterisks are
    left in place so a later pass can still see *italic* and **bold**.
    """
    lines = [line for line in md.splitlines() if line.strip()]
    if not lines:
        return None
    items: list[str] = []
    for line in lines:
        match = _LIST_MARKER_RE.match(line.lstrip())
        if match:
            items.append(line.lstrip()[match.end() :].strip())
            continue
        if not items:
            return None
        items[-1] = f"{items[-1]} {line.strip()}".strip()
    return items or None


def _without_tags(md: str) -> str:
    text = _SUP_TAG_RE.sub("", md)
    return _TAG_RE.sub("", text)


def _collapse_line(text: str) -> str:
    return re.sub(r"[ \t]+", " ", text).strip()


def flatten_markdown(md: str) -> str:
    """Drop inline markdown emphasis and leftover HTML tags for clean segment text.

    Bullet markers are removed first, and each item stays on its own line, so a
    line-leading * is not paired with the next bullet as emphasis.
    """
    text = _without_tags(md)
    items = list_items(text)
    if items is not None:
        cleaned = [_collapse_line(_EMPH_RE.sub(r"\1", item)) for item in items]
        return "\n".join(item for item in cleaned if item)
    text = _EMPH_RE.sub(r"\1", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def display_markdown(md: str) -> str | None:
    """Normalize a paragraph's markdown for the Reader's `md` column.

    Applies the same sup-stripping and whitespace collapsing as
    flatten_markdown but KEEPS the emphasis markers, so both copies tokenize
    to the same word count (narration alignment relies on that). List items
    stay on their own lines in both copies. Returns None when the markdown
    adds nothing over the flattened text, so the column only stores paragraphs
    that actually carry emphasis.
    """
    text = _without_tags(md)
    items = list_items(text)
    if items is not None:
        shown = "\n".join(item for item in (_collapse_line(item) for item in items) if item)
    else:
        shown = re.sub(r"\s+", " ", text).strip()
    return shown if shown != flatten_markdown(md) else None


def _segment(
    seq: int,
    kind: str,
    text: str,
    page: int | None,
    md: str | None = None,
    locator: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "id": str(uuid.uuid4()),
        "sequence_index": seq,
        "kind": kind,
        "text": text,
        "md": md,
        "locator": locator if locator is not None else {"page": page},
    }


def _paragraph_segment(seq: int, para: Paragraph) -> dict[str, Any] | None:
    text = flatten_markdown(para.md)
    if not text:
        return None
    if para.figure is not None:
        locator: dict[str, Any] = {"page": para.page}
        path = para.figure.get("path")
        crop_path = para.figure.get("crop_path")
        bbox = para.figure.get("bbox")
        if path:
            locator["path"] = path
        if crop_path:
            locator["crop_path"] = crop_path
        if bbox:
            locator["bbox"] = bbox
        return _segment(seq, "figure", text, para.page, locator=locator)
    return _segment(seq, "paragraph", text, para.page, display_markdown(para.md))


def build_segments_and_chapters(
    book: Book,
    *,
    source_id: str,
    workspace_id: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (ndr_segment_rows, document_chapter_rows)."""
    segments: list[dict[str, Any]] = []
    chapters: list[dict[str, Any]] = []
    seq = 0

    for chapter_index, chapter in enumerate(book.chapters):
        chapter_segment_ids: list[str] = []

        head = _segment(seq, "heading", chapter.title, chapter.page)
        seq += 1
        segments.append(head)
        chapter_segment_ids.append(head["id"])

        for para in chapter.intro:
            row = _paragraph_segment(seq, para)
            if row is None:
                continue
            seq += 1
            segments.append(row)
            chapter_segment_ids.append(row["id"])

        chapter_sections: list[dict[str, Any]] = []

        for section in chapter.sections:
            sec_head = _segment(seq, "heading", section.title, section.page)
            section_segment_ids = [sec_head["id"]]
            seq += 1
            segments.append(sec_head)
            chapter_segment_ids.append(sec_head["id"])
            for para in section.body:
                row = _paragraph_segment(seq, para)
                if row is None:
                    continue
                seq += 1
                segments.append(row)
                chapter_segment_ids.append(row["id"])
                section_segment_ids.append(row["id"])

            chapter_sections.append(
                {
                    "title": section.title,
                    "level": 2,
                    "sequence_index": sec_head["sequence_index"],
                    "heading_segment_id": sec_head["id"],
                    "segment_ids": section_segment_ids,
                }
            )

        chapters.append(
            {
                "id": str(uuid.uuid4()),
                "source_id": source_id,
                "workspace_id": workspace_id,
                "sequence_index": chapter_index,
                "title": chapter.title,
                "level": 1,
                "segment_ids": chapter_segment_ids,
                "sections": chapter_sections,
            }
        )

    # attach source/workspace to segment rows (matches chunk_parsed_document shape)
    for row in segments:
        row["source_id"] = source_id
        row["workspace_id"] = workspace_id

    return segments, chapters
