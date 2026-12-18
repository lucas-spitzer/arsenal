"""Crop and prompt helpers for captioned book figures.

The image call itself lives outside Intellex, because the image client belongs
to Mathesys. This module only finds the printed region and writes the prompt:
an exact replica of the crop, with the Arsenal look and no other change.
"""
from __future__ import annotations

from typing import Any

import fitz

from app.intellex.structuring.models import Book
from app.services.discussion_visuals import study_figure_style

COPY_LINE = (
    "EXACT REPLICA. The attached reference image is the original printed figure. "
    "Reproduce that figure exactly, then restyle it. Restyle means palette, type, "
    "and rules only."
)
REPLICA_LOCK = (
    "The result must be an exact replica of the reference image with only the "
    "Arsenal look applied. Copy every shape, icon, arrow, line, box, number, word, "
    "and label. Keep the same layout, the same order, the same wording, and the "
    "same relationships. Do not add, remove, rename, translate, simplify, "
    "rearrange, or invent anything. Do not redraw the idea from the caption. "
    "The caption names this printed figure. It is not a description to illustrate. "
    "If the style brief conflicts with the reference image, follow the reference image."
)
_ASPECTS = {
    "1:1": 1.0,
    "3:2": 3 / 2,
    "2:3": 2 / 3,
    "4:3": 4 / 3,
    "3:4": 3 / 4,
    "16:9": 16 / 9,
    "9:16": 9 / 16,
}


def restyle_prompt(caption: str) -> str:
    """Replica rule, then the Arsenal look, then the replica rule again.

    The style brief sits in the middle so it cannot outrank the copy. The caption
    is the printed label, not a brief to invent from.
    """
    return (
        f"{COPY_LINE}\n\n{REPLICA_LOCK}\n\n"
        f"{study_figure_style()}\n\n"
        f"{REPLICA_LOCK}\n\n"
        f"Printed caption: {caption}"
    )


def iter_paragraphs(book: Book):
    for chapter in book.chapters:
        yield from chapter.intro
        for section in chapter.sections:
            yield from section.body


def aspect_for_bbox(bbox: list[float] | tuple[float, ...]) -> str:
    width = abs(float(bbox[2]) - float(bbox[0])) or 1.0
    height = abs(float(bbox[3]) - float(bbox[1])) or 1.0
    ratio = width / height
    return min(_ASPECTS, key=lambda name: abs(_ASPECTS[name] - ratio))


def crop_pdf_figure(
    pdf_bytes: bytes,
    *,
    page: int,
    bbox: list[float] | tuple[float, ...],
) -> bytes:
    """Render the figure's box from a 1-based PDF page as PNG.

    Coordinates at or below 1.5 are fractions of the page. Larger coordinates
    are PDF points from the top-left, which is the space PyMuPDF crops in.
    """
    if page < 1 or len(bbox) != 4:
        raise ValueError("A figure crop needs a page and a four-value box.")
    document = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        if page > document.page_count:
            raise ValueError(f"Page {page} is outside the PDF.")
        pdf_page = document[page - 1]
        rect = pdf_page.rect
        x0, y0, x1, y1 = (float(value) for value in bbox)
        if max(abs(x0), abs(y0), abs(x1), abs(y1)) <= 1.5:
            x0, x1 = x0 * rect.width, x1 * rect.width
            y0, y1 = y0 * rect.height, y1 * rect.height
        box = fitz.Rect(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
        box = (box + (-2, -2, 2, 2)) & rect
        if box.is_empty or box.width < 2 or box.height < 2:
            raise ValueError("The figure box does not land on the page.")
        pixmap = pdf_page.get_pixmap(clip=box, dpi=144)
        return pixmap.tobytes("png")
    finally:
        document.close()


def public_figure_locator(locator: dict[str, Any], url: str | None) -> dict[str, Any]:
    """Locator the reader receives: a signed url, without the private object keys."""
    shown = {
        key: value
        for key, value in locator.items()
        if key not in {"path", "crop_path"}
    }
    if url:
        shown["url"] = url
    return shown
