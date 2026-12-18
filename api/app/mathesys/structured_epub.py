"""Render the structured Book to EPUB.

The Create EBook stage reuses the existing app.mathesys.epub_builder.build_epub
(already covered by tests). This module only converts the Book's markdown body
into per-chapter XHTML bodies, preserving inline emphasis (*italic* -> <em>,
**bold** -> <strong>) that the plain-text segment path would otherwise lose, and
emitting exactly the three KEEP types: <h1> chapter, <h2> section, <p> body.
"""
from __future__ import annotations

import html
import re
from typing import Any

from app.intellex.structuring.chapter_titles import display_chapter_title
from app.intellex.structuring.chunk import list_items
from app.intellex.structuring.models import Book, Paragraph

_SUP_RE = re.compile(r"<sup>.*?</sup>", re.IGNORECASE | re.DOTALL)
_UNICODE_SUP_RE = re.compile(r"[\u00b2\u00b3\u00b9\u2070\u2074-\u2079]+")
_STRONG_RE = re.compile(r"\*\*(.+?)\*\*", re.DOTALL)
_EM_RE = re.compile(r"\*(.+?)\*", re.DOTALL)


def _md_to_html(md: str) -> str:
    text = _SUP_RE.sub("", md)
    text = _UNICODE_SUP_RE.sub("", text)
    text = html.escape(text, quote=False)
    text = _STRONG_RE.sub(r"<strong>\1</strong>", text)
    text = _EM_RE.sub(r"<em>\1</em>", text)
    return re.sub(r"\s+", " ", text).strip()


def _append_paragraph(
    parts: list[str],
    images_out: list[dict[str, Any]],
    para: Paragraph,
    images: dict[str, bytes] | None,
) -> None:
    figure = para.figure if isinstance(getattr(para, "figure", None), dict) else None
    path = figure.get("path") if figure else None
    content = images.get(path) if images and isinstance(path, str) else None
    items = list_items(para.md)
    if items and figure is None:
        lis = "".join(f"<li>{_md_to_html(item)}</li>" for item in items if item.strip())
        if lis:
            parts.append(f"<ul>{lis}</ul>")
            return
    caption = _md_to_html(para.md)
    if figure is not None and content and caption:
        file_name = f"images/figure-{len(images_out) + 1:03d}.png"
        images_out.append({"file_name": file_name, "content": content})
        plain = re.sub(r"<[^>]+>", " ", para.md)
        plain = re.sub(r"\s+", " ", plain).strip()
        alt = html.escape(plain, quote=True)
        parts.append(
            f'<figure><img src="{file_name}" alt="{alt}"/>'
            f"<figcaption>{caption}</figcaption></figure>"
        )
        return
    if caption:
        parts.append(f"<p>{caption}</p>")


def book_to_epub_chapters(
    book: Book,
    images: dict[str, bytes] | None = None,
) -> list[dict[str, Any]]:
    """Return [{title, xhtml_body}] for app.mathesys.epub_builder.build_epub.

    When `images` holds the PNG bytes for a figure slot's storage path, the
    chapter also carries an `images` list for the EPUB packager.
    """
    chapters: list[dict[str, Any]] = []
    for chapter in book.chapters:
        title = display_chapter_title(chapter.title)
        parts = [f"<h1>{html.escape(title)}</h1>"]
        packed: list[dict[str, Any]] = []
        for para in chapter.intro:
            _append_paragraph(parts, packed, para, images)
        for section in chapter.sections:
            parts.append(f"<h2>{html.escape(section.title)}</h2>")
            for para in section.body:
                _append_paragraph(parts, packed, para, images)
        row: dict[str, Any] = {"title": title, "xhtml_body": "".join(parts)}
        if packed:
            row["images"] = packed
        chapters.append(row)
    return chapters
