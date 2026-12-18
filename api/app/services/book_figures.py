"""Redraw captioned book figures from a crop of the printed page.

The image model must return an exact replica of the crop, restyled and nothing else. When the
redraw times out, is filtered, or comes back empty, the slot keeps the crop.
A caption alone is never sent as a second attempt.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout

from app.intellex.structuring.models import Book
from app.intellex.structuring.restyle_figures import (
    aspect_for_bbox,
    crop_pdf_figure,
    iter_paragraphs,
    restyle_prompt,
)
from app.mathesys.study_material.images import ImageClient, ImageGenerationError, ImageRequest
from app.mathesys.study_material.inputs import ComponentFile
from app.services.discussion_visuals import (
    DISCUSSION_FIGURE_TIMEOUT_SECONDS,
    DISCUSSION_IMAGE_SIZE,
)

logger = logging.getLogger(__name__)


def _generate(client: ImageClient, request: ImageRequest):
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(client.generate, request)
        try:
            return future.result(timeout=DISCUSSION_FIGURE_TIMEOUT_SECONDS)
        except FuturesTimeout as exc:
            future.cancel()
            raise TimeoutError("The figure took too long.") from exc


def restyle_book_figures(
    book: Book,
    pdf_bytes: bytes,
    *,
    image_client: ImageClient,
    store_image: Callable[[str, bytes], str],
    path_for: Callable[[int, bool], str],
) -> dict[str, int]:
    """Crop each figure, redraw it, and point the slot at the image to show.

    `path_for(index, crop)` returns the storage key. `store_image` writes the
    bytes and returns that key. A failed redraw leaves `path` on the crop.
    """
    restyled = 0
    fallback = 0
    index = 0
    for paragraph in iter_paragraphs(book):
        figure = paragraph.figure
        if not isinstance(figure, dict):
            continue
        bbox = figure.get("bbox")
        if not isinstance(bbox, (list, tuple)) or len(bbox) != 4 or paragraph.page is None:
            continue
        index += 1
        try:
            crop = crop_pdf_figure(pdf_bytes, page=paragraph.page, bbox=bbox)
        except Exception:
            logger.exception("Could not crop figure on page %s", paragraph.page)
            continue
        crop_path = store_image(path_for(index, True), crop)
        figure["crop_path"] = crop_path
        figure["path"] = crop_path
        request = ImageRequest(
            prompt=restyle_prompt(paragraph.md),
            aspect_ratio=aspect_for_bbox(bbox),
            image_size=DISCUSSION_IMAGE_SIZE,
            resolution=DISCUSSION_IMAGE_SIZE,
            references=[
                ComponentFile(filename=f"figure-{index}.png", mime_type="image/png", content=crop)
            ],
        )
        try:
            result = _generate(image_client, request)
            if not result.data:
                raise ImageGenerationError("The provider returned an empty image.")
            figure["path"] = store_image(path_for(index, False), result.data)
            restyled += 1
        except Exception:
            logger.exception("Figure restyle failed; keeping the crop")
            fallback += 1
    return {"restyled": restyled, "fallback": fallback, "cropped": index}
