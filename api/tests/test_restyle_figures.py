import zipfile
from io import BytesIO

import fitz

from app.intellex.structuring.models import Book, Chapter, Paragraph, book_from_dict
from app.intellex.structuring.restyle_figures import public_figure_locator
from app.services.book_figures import restyle_book_figures
from app.mathesys.epub_builder import build_epub
from app.mathesys.structured_epub import book_to_epub_chapters
from app.mathesys.study_material.images import ImageGenerationError, ImageResult


def _pdf() -> bytes:
    document = fitz.open()
    page = document.new_page(width=200, height=200)
    page.draw_rect(fitz.Rect(20, 30, 120, 100), color=(0, 0, 0), fill=(0.58, 0, 0))
    data = document.tobytes()
    document.close()
    return data


def _book() -> Book:
    return Book(
        chapters=[
            Chapter(
                title="Chapter 1",
                page=1,
                intro=[
                    Paragraph(
                        md="FIGURE 1.1 The three key objectives.",
                        page=1,
                        figure={
                            "bbox": [20, 30, 120, 100],
                            "path": None,
                            "crop_path": None,
                        },
                    )
                ],
            )
        ]
    )


class RecordingClient:
    provider = "google"
    model = "gemini-nano-banana-2.1"

    def __init__(self, result: ImageResult | None = None, error: Exception | None = None) -> None:
        self.requests = []
        self.result = result
        self.error = error

    def generate(self, request):
        self.requests.append(request)
        if self.error:
            raise self.error
        return self.result


def _styled() -> ImageResult:
    return ImageResult(
        data=b"\x89PNG\r\n\x1a\nstyled",
        mime_type="image/png",
        width=8,
        height=8,
        model="gemini-nano-banana-2.1",
        provider="google",
        token_usage={},
        settings={},
    )


def test_redraw_prompt_copies_the_crop_in_the_arsenal_style() -> None:
    stored: dict[str, bytes] = {}

    def store(path: str, data: bytes) -> str:
        stored[path] = data
        return path

    client = RecordingClient(_styled())
    book = _book()

    counts = restyle_book_figures(
        book,
        _pdf(),
        image_client=client,
        store_image=store,
        path_for=lambda index, crop: f"figures/{index}-crop.png" if crop else f"figures/{index}.png",
    )

    request = client.requests[0]
    assert counts == {"restyled": 1, "fallback": 0, "cropped": 1}
    assert "#940000" in request.prompt
    assert "What to show" not in request.prompt
    assert request.prompt.startswith("EXACT REPLICA.")
    assert request.prompt.count("exact replica of the reference image") == 2
    assert request.prompt.rfind("follow the reference image") > request.prompt.rfind("#940000")
    assert "Do not add, remove, rename, translate, simplify, rearrange, or invent anything." in request.prompt
    assert request.image_size == "1K"
    assert request.references[0].content == stored["figures/1-crop.png"]
    assert request.references[0].content.startswith(b"\x89PNG")
    assert book.chapters[0].intro[0].figure["path"] == "figures/1.png"
    assert stored["figures/1.png"] == b"\x89PNG\r\n\x1a\nstyled"
    rebuilt = book_from_dict(book.to_dict())
    assert rebuilt.chapters[0].intro[0].figure["path"] == "figures/1.png"
    assert rebuilt.chapters[0].intro[0].figure["crop_path"] == "figures/1-crop.png"


def test_failed_redraw_leaves_the_crop_in_the_slot() -> None:
    stored: dict[str, bytes] = {}

    def store(path: str, data: bytes) -> str:
        stored[path] = data
        return path

    client = RecordingClient(error=ImageGenerationError("filtered"))
    book = _book()

    counts = restyle_book_figures(
        book,
        _pdf(),
        image_client=client,
        store_image=store,
        path_for=lambda index, crop: f"figures/{index}-crop.png" if crop else f"figures/{index}.png",
    )

    figure = book.chapters[0].intro[0].figure
    assert counts["fallback"] == 1
    assert counts["restyled"] == 0
    assert figure["path"] == "figures/1-crop.png"
    assert figure["path"] == figure["crop_path"]
    assert "figures/1.png" not in stored
    assert stored["figures/1-crop.png"].startswith(b"\x89PNG")


def test_epub_embeds_the_figure_with_the_caption_as_its_name() -> None:
    png = b"\x89PNG\r\n\x1a\nbook"
    book = Book(
        chapters=[
            Chapter(
                title="Chapter 1",
                page=1,
                intro=[
                    Paragraph(
                        md="FIGURE 1.1 The triad.",
                        page=1,
                        figure={"path": "figures/figure-001.png", "bbox": [0, 0, 1, 1]},
                    )
                ],
            )
        ]
    )
    chapters = book_to_epub_chapters(book, images={"figures/figure-001.png": png})
    xhtml = chapters[0]["xhtml_body"]
    assert 'alt="FIGURE 1.1 The triad."' in xhtml
    assert "<figcaption>FIGURE 1.1 The triad.</figcaption>" in xhtml

    epub_bytes = build_epub(
        title="Chapter",
        author="Arsenal",
        identifier=None,
        language="en",
        publication_date=None,
        chapters=chapters,
    )
    with zipfile.ZipFile(BytesIO(epub_bytes)) as archive:
        pngs = [name for name in archive.namelist() if name.endswith(".png")]
        assert pngs
        assert archive.read(pngs[0]) == png


def test_public_figure_locator_signs_the_url_and_hides_the_object_key() -> None:
    locator = public_figure_locator(
        {"page": 3, "path": "private/figure.png", "crop_path": "private/crop.png"},
        "https://signed.example/figure.png",
    )
    assert locator == {"page": 3, "url": "https://signed.example/figure.png"}
