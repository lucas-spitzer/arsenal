"""Stage: STRUCTURE (document-structure-classify).

Turn the trimmed element stream into a clean chapter/section/body Book. This is
where the three KEEP rules are applied and where chapter grouping happens -- so
it replaces the old deconstruct-document step as well as the structural half of
prepare-document.

  H1 chapters: a heading matching the division pattern ("Chapter 1",
      "CHAPTER ONE", "Chapter IV", "Part II", or "Chapter 1: Title"). A bare
      marker is merged with following
      title-line headings (and a short title-case text line, when LlamaParse
      failed to mark it as a heading) until the first ALL-CAPS subsection.
      Doctrine books keep the familiar "Chapter N Title" form; multi-line
      academic titles join with a colon.
  H2 sections: EVERY other in-body heading, regardless of LlamaParse `level`
      (which is too noisy to separate chapters from sections). A heading with
      no body before the next title-case line is treated as one section
      ("OPLAN 316: When the Cold War Almost Went Hot"), matching doctrine
      vignette titles like "ANZIO: A MODEL OF TACTICAL INDECISIVENESS".
  Body: every `text` element in reading order, attached to its section (or to
      the chapter intro before the first section). Text split by a PDF page
      boundary or an omitted visual is rejoined conservatively. Footnote/citation
      superscript markers are stripped by default because they point into a
      removed notes section and would otherwise dangle. Page-level footnote
      bodies (LlamaParse `footnote` layout, or a leading <sup>n</sup> marker),
      "Source:" citation callouts, and unlabeled photo-credit lines after a
      dropped figure are omitted the same way captions are, so they cannot
      appear in the EPUB or glue themselves onto the previous sentence.
      Chapter epigraphs stay as separate paragraphs (quote vs attribution)
      so EPUB spacing is preserved. In-chapter lists are body paragraphs too.
      They never become headings, and they do not join the paragraphs around
      them. Code and diagrams stay dropped.
      A heading that is a full sentence stays body text under the current
      section. An all-caps exam-objectives banner ending in "INCLUDE:" is
      dropped rather than opened as a section. `Note`, `Tip`, `Exam Note`,
      and `Exam Tip` are ordinary subsections. Plural `Notes` is still the
      citation section that runs until the next chapter, and so is
      `Review Questions`. `Summary` and `Exam Essentials` stay in the chapter.

Non-text, non-heading elements (code, diagrams, images) are not one of the
three KEEP types and are dropped, with counts reported. Standalone captions for
those omitted visuals are dropped as well; inline prose references are retained.
Omitted visuals and their captions are transparent to paragraph continuity so a
sentence interrupted by a figure can be rejoined.
A `FIGURE` or `Fig.` caption that shares a page with a printed figure is kept
as a figure slot: the plain caption, the page, and that figure's box. The box
comes from an image item, or from a text stand-in (`icon:`, `drawing:`,
`image:`, `photo:`, `diagram:`) whose layout label is the picture. Tags such
as `<u>` are stripped before the caption is recognized. The redraw step fills
in the image. The stand-in sentence stays dropped. Other captions stay omitted.
A `photo:` or `image:` description on a page that has a text layer is a content
picture. The words the parser transcribed from that picture are dropped, and a
short note takes their place. Decorative `logo:` and `icon:` lines stay silent.
"""
from __future__ import annotations

import re
import unicodedata
from collections import defaultdict

from app.intellex.heading_classification import is_doctrinal_subsection_heading
from app.intellex.structuring.boundaries import (
    DEFAULT_CHAPTER_RE,
    chapter_heading_label,
    is_back_matter_heading,
    is_chapter_marker,
)
from app.intellex.structuring.models import Book, Chapter, Element, Paragraph, Section
from app.intellex.structuring.validate import layer_norm

_SUP_TAG_RE = re.compile(r"<sup>.*?</sup>", re.IGNORECASE | re.DOTALL)
_UNICODE_SUP_RE = re.compile(r"[\u00b2\u00b3\u00b9\u2070\u2074-\u2079]+")
_VISUAL_CAPTION_RE = re.compile(
    r"^\s*(?:figure|fig\.?|table|tbl\.?|plate|exhibit|chart|diagram|"
    r"illustration|map|photo)\s+(?:\d+|[ivxlcdm]+)\s*(?:[.:\-–—]|$)",
    re.IGNORECASE,
)
_PARAGRAPH_END_RE = re.compile(r"""[.!?]["'”’)\]]*\s*$""")
_TRAILING_EMPHASIS_RE = re.compile(r"[*_]+$")
_LEADING_EMPHASIS_RE = re.compile(r"^[*_]+")
_ATTRIBUTION_LINE_RE = re.compile(r"^\s*[—–\-]\s*\S")
_ATTRIBUTION_SPLIT_RE = re.compile(r"\n+(?=\s*[*_]*[—–\-]\s*\S)")
_MAX_CAPTION_LENGTH = 200
_MAX_ORPHAN_TITLE_LENGTH = 90
_MAX_ORPHAN_TITLE_WORDS = 14
_ORPHAN_TITLE_START_RE = re.compile(r"""^["“'‘]?[A-Z]""")
_TITLE_END_PUNCT_RE = re.compile(r"""[.:?!]["“'’”]*$""")
_SMALL_TITLE_WORDS = frozenset({
    "a", "an", "the", "and", "or", "of", "to", "for", "in", "on", "at",
    "by", "from", "after", "into", "with",
})
_OMITTED_VISUAL_TYPES = frozenset(
    {"image", "figure", "diagram", "chart", "illustration", "photo", "code"}
)
_IMAGE_ITEM_TYPES = frozenset(
    {"image", "figure", "diagram", "chart", "illustration", "photo"}
)
_FIGURE_LAYOUT_LABELS = _IMAGE_ITEM_TYPES
_FIGURE_STANDIN_RE = re.compile(
    r"^(?:icon|drawing|image|photo|diagram)\s*:\s*",
    re.IGNORECASE,
)
_TAG_RE = re.compile(r"<[^>]+>")
_VISUAL_LAYOUT_LABELS = frozenset(
    {"image", "figure", "diagram", "chart", "illustration", "photo", "caption", "table"}
)
_NON_SECTION_LAYOUT_LABELS = _VISUAL_LAYOUT_LABELS | {
    "header",
    "footer",
    "footnote",
    "endnote",
}
_FOOTNOTE_LAYOUT_LABELS = frozenset({"footnote", "endnote"})
_VISUAL_KIND_RE = re.compile(
    r"^(?:logo|icon|image|seal|emblem|ornament|banner|photo)\s*:\s*",
    re.IGNORECASE,
)
_LOWERCASE_DESCRIPTION_RE = re.compile(r"(?:[a-z][\w'-]*\s+)*[a-z][\w'-]*\s*")
_FOOTNOTE_START_RE = re.compile(r"^\s*<sup>\s*\d+\s*</sup>", re.IGNORECASE)
_SOURCE_NOTE_RE = re.compile(r"^\s*[*_]*Source\s*:", re.IGNORECASE)
_MAX_VISUAL_CREDIT_WORDS = 20
_MAX_VISUAL_CREDIT_LENGTH = 160
_FRAGMENTED_VISUAL_MAX_CONFIDENCE = 0.5
_FRAGMENTED_VISUAL_MIN_BOXES = 4
_CONTENT_IMAGE_RE = re.compile(r"^(?:photo|image)\s*:\s*(.*)$", re.IGNORECASE)
# Spoken words only. Digits, markdown, and symbols are left out: narration
# counts words with text.split(), and a token such as "1944" or "*" can make
# the audio word count disagree and fail the clip.
_SPOKEN_WORD_RE = re.compile(r"[A-Za-z']+")
_MAX_IMAGE_DESCRIPTION_WORDS = 12
_IMAGE_NOTE_FALLBACK = "An image is not included here."
_SENTENCE_HEADING_MIN_WORDS = 8
_REVIEW_QUESTIONS_RE = re.compile(r"^review questions$", re.IGNORECASE)
_FIGURE_CAPTION_RE = re.compile(
    r"^\s*(?:figure|fig\.?)\s+(?:\d+(?:\.\d+)*|[ivxlcdm]+)\b",
    re.IGNORECASE,
)
_FIGURE_CAPTION_PREFIX_RE = re.compile(
    r"^\s*(?:figure|fig\.?)\s+(?:\d+(?:\.\d+)*|[ivxlcdm]+)\s*[.:\u2013\u2014-]?\s*",
    re.IGNORECASE,
)
# A page number alone is not a text layer. Real prose on the commission page
# is far longer than this.
_MIN_TEXT_LAYER_CHARS = 80
# Plate fragments ("IN CONGRESS.", "Henry Laurens, PRESIDENT.") are shorter
# than a real paragraph, and a one-word token would match the surrounding prose.
_MIN_LAYER_WORDS = 4
_LAYER_NEEDLE_WORDS = 10


def _strip_visual_prefix(line: str) -> str:
    """Drop a parser ornament description, keeping a title that follows it.

    "logo: decorative flourish The Profession of Arms" keeps
    "The Profession of Arms". A line that is only the description becomes empty.
    """
    match = _VISUAL_KIND_RE.match(line)
    if not match:
        return line
    rest = line[match.end():]
    description = _LOWERCASE_DESCRIPTION_RE.match(rest)
    if description is None:
        return rest.strip()
    return rest[description.end():].strip()


def heading_lines(text: str) -> list[str]:
    """Heading text split into title lines, without ornament descriptions or footnote tags."""
    lines: list[str] = []
    for raw in (text or "").splitlines():
        line = strip_footnote_markers(_strip_visual_prefix(raw.strip()))
        if line:
            lines.append(line)
    return lines


def _is_pure_visual_description(text: str) -> bool:
    nonempty = [line.strip() for line in (text or "").splitlines() if line.strip()]
    if not nonempty:
        return False
    return all(_VISUAL_KIND_RE.match(line) and not _strip_visual_prefix(line) for line in nonempty)


def _spoken_description(raw: str) -> str:
    """Reduce a parser image label to words a narrator can read as written."""
    text = strip_footnote_markers(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    text = unicodedata.normalize("NFKD", text)
    text = text.encode("ascii", "ignore").decode("ascii")
    words = [word.lower() for word in _SPOKEN_WORD_RE.findall(text)]
    return " ".join(words[:_MAX_IMAGE_DESCRIPTION_WORDS])


def _image_note_sentence(description: str) -> str:
    """Plain sentence for an omitted picture. Empty description uses the fallback."""
    if not description:
        return _IMAGE_NOTE_FALLBACK
    first = description.split()[0]
    if first in {"a", "an", "the"}:
        shown = description
    else:
        article = "an" if first[:1] in "aeiou" else "a"
        shown = f"{article} {description}"
    return f"An image is not included here. It shows {shown}."


def _content_image_note(text: str) -> str | None:
    """Return the note for a photo or image description, else None.

    The result is plain sentences with no markup. The ebook prints them and
    narration speaks the same words. "photo: historical commission document"
    becomes "An image is not included here. It shows a historical commission
    document." Logo and icon lines are ornaments and return None.
    """
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    if len(lines) != 1:
        return None
    match = _CONTENT_IMAGE_RE.match(lines[0])
    if match is None:
        return None
    return _image_note_sentence(_spoken_description(match.group(1)))


def _figure_caption_note(text: str) -> str | None:
    """Note for a FIGURE caption, else None. The figure label itself is not spoken."""
    stripped = (text or "").strip()
    if not is_standalone_visual_caption(stripped):
        return None
    if _FIGURE_CAPTION_RE.match(stripped) is None:
        return None
    body = _FIGURE_CAPTION_PREFIX_RE.sub("", stripped, count=1)
    return _image_note_sentence(_spoken_description(body))


def _is_review_questions_heading(text: str) -> bool:
    """True for the heading that ends a textbook chapter's instructional body."""
    lines = heading_lines(text)
    return len(lines) == 1 and bool(_REVIEW_QUESTIONS_RE.match(lines[0].strip()))


def _is_objectives_banner(text: str) -> bool:
    """True for an all-caps exam-objectives label such as '...INCLUDE:'."""
    lines = heading_lines(text)
    if len(lines) != 1:
        return False
    line = lines[0].strip()
    if not line.endswith(":"):
        return False
    letters = [character for character in line if character.isalpha()]
    if not letters or any(character.islower() for character in letters):
        return False
    return line[:-1].rstrip().lower().endswith("include")


def _is_sentence_heading(text: str) -> bool:
    """True when a heading is a full sentence rather than a short title."""
    lines = heading_lines(text)
    if len(lines) != 1:
        return False
    line = lines[0].strip()
    if not _paragraph_looks_complete(line):
        return False
    return len(line.split()) >= _SENTENCE_HEADING_MIN_WORDS


def _ends_chapter_body(text: str) -> bool:
    """True for citation endnotes or the textbook review-question block."""
    return is_back_matter_heading(text) or _is_review_questions_heading(text)


def _page_layer(page: int | None, pdf_pages: list[str] | None) -> str:
    if not pdf_pages or not isinstance(page, int):
        return ""
    index = page - 1
    if index < 0 or index >= len(pdf_pages):
        return ""
    return pdf_pages[index]


def _page_has_text_layer(page: int | None, pdf_pages: list[str] | None) -> bool:
    return len(_page_layer(page, pdf_pages)) >= _MIN_TEXT_LAYER_CHARS


def _in_text_layer(element: Element, pdf_pages: list[str] | None) -> bool:
    """True when this item is authored prose, not words read off a picture."""
    page_text = _page_layer(element.page, pdf_pages)
    if len(page_text) < _MIN_TEXT_LAYER_CHARS:
        return False
    words = layer_norm(element.text or element.md or "").split()
    if len(words) < _MIN_LAYER_WORDS:
        return False
    return " ".join(words[:_LAYER_NEEDLE_WORDS]) in page_text


def _image_splits_sentence(
    previous: Element,
    current: Element,
    *,
    strip_markers: bool,
) -> bool:
    """True when the picture sits inside a sentence, not between two of them.

    A trailing citation such as <sup>5</sup> does not keep the sentence open.
    """
    if current.type != "text" or not _continues_paragraph(previous, current):
        return False
    previous_md = previous.md or previous.text
    if strip_markers:
        previous_md = strip_footnote_markers(previous_md)
    return not _paragraph_looks_complete(previous_md)


def _stops_image_block(
    element: Element,
    pdf_pages: list[str] | None,
    chapter_re: str,
) -> bool:
    """True when this item ends a picture's transcribed words."""
    if is_chapter_marker(element.text, chapter_re):
        return True
    if _ends_chapter_body(element.text):
        return True
    if _is_page_footnote(element):
        return False
    return _in_text_layer(element, pdf_pages)


def _advance_past_visuals(elements: list[Element], index: int, count: int) -> int:
    while index < count and _is_pure_visual_description(elements[index].text):
        index += 1
    return index


def strip_footnote_markers(md: str) -> str:
    out = _SUP_TAG_RE.sub("", md)
    out = _UNICODE_SUP_RE.sub("", out)
    out = re.sub(r"[ \t]{2,}", " ", out)
    out = re.sub(r"\s+([,.;:!?])", r"\1", out)
    return out.strip()


def plain_markup(text: str) -> str:
    """Drop tags so a caption can be recognized and stored as prose."""
    cleaned = _TAG_RE.sub(" ", text or "")
    return re.sub(r"\s+", " ", cleaned).strip()


def is_figure_caption(text: str) -> bool:
    """True for a standalone FIGURE or Fig. caption, after tags are stripped."""
    plain = plain_markup(text)
    if not plain or len(plain) > _MAX_CAPTION_LENGTH:
        return False
    return is_standalone_visual_caption(plain) and _FIGURE_CAPTION_RE.match(plain) is not None


def is_standalone_visual_caption(text: str) -> bool:
    """Return whether a short text item is a label for an omitted visual.

    Requiring the identifier at the start and punctuation after its number
    deliberately preserves prose such as "As shown in Figure 1..." and
    "Figure 1 shows...".
    """
    stripped = text.strip()
    return len(stripped) <= _MAX_CAPTION_LENGTH and bool(_VISUAL_CAPTION_RE.match(stripped))


def _looks_like_fragmented_visual_text(element: Element) -> bool:
    """Detect OCR assembled from many low-confidence labels inside a visual."""
    return (
        element.type == "text"
        and set(element.layout_labels) == {"text"}
        and element.max_layout_confidence is not None
        and element.max_layout_confidence <= _FRAGMENTED_VISUAL_MAX_CONFIDENCE
        and element.layout_fragment_count >= _FRAGMENTED_VISUAL_MIN_BOXES
    )


def _fragmented_visual_pages(elements: list[Element]) -> set[int | None]:
    """Pages where a generic heading fronts fragmented map/diagram OCR."""
    ambiguous_heading_pages = {
        element.page
        for element in elements
        if element.type == "heading" and set(element.layout_labels) == {"text"}
    }
    return {
        element.page
        for element in elements
        if element.page in ambiguous_heading_pages
        and _looks_like_fragmented_visual_text(element)
    }


def _explicit_visual_pages(elements: list[Element]) -> set[int | None]:
    return {
        element.page
        for element in elements
        if element.type in _OMITTED_VISUAL_TYPES
        or set(element.layout_labels) & _VISUAL_LAYOUT_LABELS
    }


def _is_visual_description(
    element: Element,
    *,
    fragmented_visual_pages: set[int | None],
    explicit_visual_pages: set[int | None],
) -> bool:
    labels = set(element.layout_labels)
    visual_labels = labels & _VISUAL_LAYOUT_LABELS
    nonvisual_labels = labels - _VISUAL_LAYOUT_LABELS
    if visual_labels and not nonvisual_labels:
        return True
    if "image" in visual_labels and "paragraph_title" in nonvisual_labels:
        return True
    if (
        visual_labels
        and element.min_layout_confidence is not None
        and element.min_layout_confidence <= _FRAGMENTED_VISUAL_MAX_CONFIDENCE
    ):
        return True
    if (
        not labels
        and element.page in explicit_visual_pages
        and len(element.text.split()) <= 8
        and not _paragraph_looks_complete(element.text)
    ):
        return True
    return (
        element.page in fragmented_visual_pages
        and _looks_like_fragmented_visual_text(element)
    )


def _is_page_footnote(element: Element) -> bool:
    """True for bottom-of-page notes, not in-body citations."""
    if set(element.layout_labels) & _FOOTNOTE_LAYOUT_LABELS:
        return True
    source = element.md or element.text or ""
    return bool(_FOOTNOTE_START_RE.match(source))


def _is_source_note(text: str) -> bool:
    """True for boxed bibliographic callouts such as 'Source: Coram, Boyd, 45.'"""
    return bool(_SOURCE_NOTE_RE.match(text.strip()))


def _looks_like_visual_credit(text: str) -> bool:
    """Short credit line that LlamaParse emitted as body after a dropped figure."""
    stripped = text.strip()
    if not stripped or "\n" in stripped:
        return False
    if len(stripped) > _MAX_VISUAL_CREDIT_LENGTH:
        return False
    if len(stripped.split()) > _MAX_VISUAL_CREDIT_WORDS:
        return False
    if _paragraph_looks_complete(stripped) or stripped[:1].islower():
        return False
    return True


def _is_visual_heading(
    element: Element,
    *,
    fragmented_visual_pages: set[int | None],
) -> bool:
    """Return whether parser provenance contradicts a section heading."""
    if is_figure_caption(element.text) or is_standalone_visual_caption(plain_markup(element.text)):
        return True

    labels = set(element.layout_labels)
    if not labels or "paragraph_title" in labels:
        return False
    if labels & _NON_SECTION_LAYOUT_LABELS:
        return True
    return labels == {"text"} and element.page in fragmented_visual_pages


def _paragraph_looks_complete(md: str) -> bool:
    """True when md ends a sentence after ignoring trailing markdown emphasis."""
    stripped = _TRAILING_EMPHASIS_RE.sub("", md.strip()).rstrip()
    return bool(_PARAGRAPH_END_RE.search(stripped))


def _is_attribution_line(text: str) -> bool:
    stripped = _LEADING_EMPHASIS_RE.sub("", text.strip()).lstrip()
    return bool(_ATTRIBUTION_LINE_RE.match(stripped))


def _split_epigraph_markdown(md: str) -> list[str]:
    """Split quote + attribution that LlamaParse packed into one text item."""
    parts = [part.strip() for part in _ATTRIBUTION_SPLIT_RE.split(md) if part.strip()]
    return parts if len(parts) > 1 else [md]


def _continues_paragraph(previous: Element, current: Element) -> bool:
    """Detect one paragraph split by a page break and/or omitted visual."""
    if not isinstance(previous.page, int) or not isinstance(current.page, int):
        return False
    if current.page not in (previous.page, previous.page + 1):
        return False
    previous_md = previous.md or previous.text
    current_md = (current.md or current.text).strip()
    # Epigraph attributions are their own paragraphs; never glue them to
    # neighboring quotes or body text.
    if _is_attribution_line(previous_md) or _is_attribution_line(previous.text):
        return False
    if _is_attribution_line(current_md) or _is_attribution_line(current.text):
        return False
    return not _paragraph_looks_complete(previous_md)


_PUNCT_FRAGMENT_RE = re.compile(r"""^[.!?]+["'”’)\]]*$""")
_MD_LINK_RE = re.compile(r"^\[([^\]]*)\]\(([^)]+)\)([.!?]*)$")
_URL_RE = re.compile(r"^(?:https?://|www\.)\S+$", re.IGNORECASE)


def _join_markdown(left: str, right: str) -> str:
    right_stripped = right.lstrip()
    if _PUNCT_FRAGMENT_RE.match(right_stripped):
        return f"{left.rstrip()}{right_stripped}"
    return f"{left.rstrip()} {right_stripped}"


def _visible_link(element: Element) -> str:
    """The address a reader should see for a link item, without markdown syntax."""
    raw = (element.md or "").strip()
    match = _MD_LINK_RE.match(raw)
    if match:
        label = match.group(1).strip()
        url = match.group(2).strip()
        return f"{label or url}{match.group(3)}"
    text = (element.text or "").strip()
    return text or raw


def _is_kept_link(element: Element) -> bool:
    """A hyperlink LlamaParse split out of the sentence, not a figure or code block."""
    if element.type in _OMITTED_VISUAL_TYPES or element.type == "list":
        return False
    if element.type == "link":
        return True
    return bool(_URL_RE.match(_visible_link(element).rstrip(".")))


def _title_end_has_punct(text: str) -> bool:
    return bool(_TITLE_END_PUNCT_RE.search(text.rstrip()))


def _join_title_parts(parts: list[str], *, chapter_re: str) -> str:
    """Join a chapter/section marker with following title lines.

    Bare doctrine markers keep a space ("Chapter 1 The Nature of War").
    Extra title lines that are not the first after a chapter marker join with
    a colon, matching MCU Press TOC form ("Tending to Produce: John Boyd...").
    """
    cleaned = [part.strip() for part in parts if part and part.strip()]
    if not cleaned:
        return ""
    title = cleaned[0]
    rest = cleaned[1:]
    if not rest:
        return title
    first, *more = rest
    if is_chapter_marker(cleaned[0], chapter_re) or _title_end_has_punct(title):
        title = f"{title} {first}"
    else:
        title = f"{title}: {first}"
    for part in more:
        if _title_end_has_punct(title):
            title = f"{title} {part}"
        else:
            title = f"{title}: {part}"
    return title


def _is_title_continuation_heading(
    element: Element,
    *,
    chapter_re: str,
    fragmented_visual_pages: set[int | None],
    allow_sentence: bool,
) -> bool:
    """True for a title-case heading that belongs to the previous title.

    Chapter titles may be questions ("Where Does the Marine Corps Go from Here?").
    A sentence under a section, such as an Exam Essentials lead-in, does not.
    """
    if element.type != "heading" or not element.text.strip():
        return False
    if is_chapter_marker(element.text, chapter_re):
        return False
    if _is_visual_heading(element, fragmented_visual_pages=fragmented_visual_pages):
        return False
    if _is_objectives_banner(element.text) or _ends_chapter_body(element.text):
        return False
    if _is_sentence_heading(element.text) and not allow_sentence:
        return False
    return not is_doctrinal_subsection_heading(element.text)


def _looks_like_title_case(text: str) -> bool:
    """True when most significant words are capitalized, as in a chapter subtitle."""
    words = [
        word.strip("\"“”'’")
        for word in re.split(r"\s+", text.replace("—", " "))
        if word.strip("\"“”'’")
    ]
    if len(words) < 2:
        return False
    significant = [word for word in words if word.lower() not in _SMALL_TITLE_WORDS]
    if not significant:
        return False
    capitalized = sum(1 for word in significant if word[:1].isupper())
    return capitalized / len(significant) >= 0.7


def _is_orphan_title_text(element: Element) -> bool:
    """Short title-case prose that LlamaParse emitted as `text`, not a heading."""
    if element.type != "text":
        return False
    text = (element.text or "").strip()
    if not text or "\n" in text or len(text) > _MAX_ORPHAN_TITLE_LENGTH:
        return False
    if len(text.split()) > _MAX_ORPHAN_TITLE_WORDS:
        return False
    if _paragraph_looks_complete(text) or _is_attribution_line(text):
        return False
    if is_standalone_visual_caption(text) or _is_objectives_banner(text):
        return False
    if _is_source_note(text) or _is_page_footnote(element):
        return False
    if not _ORPHAN_TITLE_START_RE.match(text):
        return False
    return _looks_like_title_case(text)


def _collect_heading_title(
    elements: list[Element],
    start_index: int,
    *,
    chapter_re: str,
    fragmented_visual_pages: set[int | None],
    absorb_orphan_title_text: bool,
    allow_sentence: bool,
) -> tuple[str, int]:
    """Return (joined title, last consumed index)."""
    label = chapter_heading_label(elements[start_index].text)
    if label:
        parts = [label]
        for line in heading_lines(elements[start_index].text):
            if line.lower() == label.lower():
                continue
            if re.match(rf"{re.escape(label)}\s+with\s+", line, re.IGNORECASE):
                continue
            parts.append(line)
    else:
        parts = heading_lines(elements[start_index].text)
    index = start_index + 1
    count = len(elements)
    index = _advance_past_visuals(elements, index, count)
    while index < count and _is_title_continuation_heading(
        elements[index],
        chapter_re=chapter_re,
        fragmented_visual_pages=fragmented_visual_pages,
        allow_sentence=allow_sentence,
    ):
        parts.extend(heading_lines(elements[index].text))
        index += 1
        index = _advance_past_visuals(elements, index, count)
    if absorb_orphan_title_text:
        while index < count and _is_orphan_title_text(elements[index]):
            parts.extend(heading_lines(elements[index].text))
            index += 1
            index = _advance_past_visuals(elements, index, count)
    return _join_title_parts(parts, chapter_re=chapter_re), index - 1


def _append_paragraph(
    *,
    chapter: Chapter,
    section: Section | None,
    md: str,
    page: int | None,
    figure: dict | None = None,
) -> Paragraph:
    para = Paragraph(md=md, page=page, figure=figure)
    if section is None:
        chapter.intro.append(para)
    else:
        section.body.append(para)
    return para


def _is_described_figure(element: Element) -> bool:
    """A text stand-in whose layout box is the printed figure.

    LlamaParse often emits the picture as `icon:` or `drawing:` text with an
    image layout label, instead of an image item. The box is still the crop.
    """
    if element.bbox is None:
        return False
    if not set(element.layout_labels) & _FIGURE_LAYOUT_LABELS:
        return False
    text = (element.text or element.md or "").strip()
    return _FIGURE_STANDIN_RE.match(text) is not None


def _image_boxes_by_page(
    elements: list[Element],
) -> dict[int | None, list[tuple[float, float, float, float] | None]]:
    boxes: dict[int | None, list[tuple[float, float, float, float] | None]] = defaultdict(list)
    for element in elements:
        if element.type in _IMAGE_ITEM_TYPES or _is_described_figure(element):
            boxes[element.page].append(element.bbox)
    return boxes


def classify(
    elements: list[Element],
    *,
    chapter_re: str = DEFAULT_CHAPTER_RE,
    strip_markers: bool = True,
    pdf_pages: list[str] | None = None,
) -> Book:
    """Build a Book. `pdf_pages` is the normalized text layer, index 0 for page 1.

    Without it, a content image cannot be told from the prose around it, so
    transcribed picture text is left in place.
    """
    book = Book()
    current_chapter: Chapter | None = None
    current_section: Section | None = None
    consumed_through = -1
    previous_body_element: Element | None = None
    previous_paragraph: Paragraph | None = None
    after_omitted_visual = False
    after_omitted_figure = False
    skipping_back_matter = False
    pending_image_note: str | None = None
    fragmented_visual_pages = _fragmented_visual_pages(elements)
    explicit_visual_pages = _explicit_visual_pages(elements)
    image_boxes = _image_boxes_by_page(elements)
    # No chapter or part labels: one chapter for the kept stream. The first
    # heading names it; every later heading stays a section.
    opening_heading_idx: int | None = None
    if elements and not any(is_chapter_marker(el.text, chapter_re) for el in elements):
        for idx, el in enumerate(elements):
            if el.type != "heading":
                continue
            lines = heading_lines(el.text)
            if not lines or is_back_matter_heading(lines[0]):
                continue
            opening_heading_idx = idx
            current_chapter = Chapter(
                title=_join_title_parts(lines, chapter_re=chapter_re),
                page=el.page,
            )
            book.chapters.append(current_chapter)
            break
        if current_chapter is None:
            current_chapter = Chapter(title="(untitled)", page=elements[0].page)
            book.chapters.append(current_chapter)

    def place_image_note(page: int | None) -> None:
        nonlocal pending_image_note
        if pending_image_note and current_chapter is not None:
            _append_paragraph(
                chapter=current_chapter,
                section=current_section,
                md=pending_image_note,
                page=page,
            )
        pending_image_note = None

    for idx, el in enumerate(elements):
        if idx <= consumed_through:
            continue
        if opening_heading_idx is not None and idx == opening_heading_idx:
            continue
        image_note = _content_image_note(el.text) or _content_image_note(el.md)
        if image_note and _page_has_text_layer(el.page, pdf_pages):
            if pending_image_note:
                place_image_note(el.page)
            pending_image_note = image_note
            book.dropped_nontext["visual_description"] = (
                book.dropped_nontext.get("visual_description", 0) + 1
            )
            after_omitted_visual = True
            continue
        if pending_image_note is not None and not _stops_image_block(
            el, pdf_pages, chapter_re
        ):
            book.dropped_nontext["visual_description"] = (
                book.dropped_nontext.get("visual_description", 0) + 1
            )
            after_omitted_visual = True
            continue
        if pending_image_note is not None:
            rejoined = False
            if (
                current_chapter is not None
                and previous_body_element is not None
                and previous_paragraph is not None
                and _image_splits_sentence(
                    previous_body_element,
                    el,
                    strip_markers=strip_markers,
                )
            ):
                md = el.md or el.text
                if strip_markers:
                    md = strip_footnote_markers(md)
                previous_paragraph.md = _join_markdown(previous_paragraph.md, md)
                rejoined = True
            place_image_note(el.page)
            previous_body_element = None
            previous_paragraph = None
            after_omitted_visual = False
            if rejoined:
                continue
        # Kickers are sometimes headings ("CHAPTER TWO") and sometimes text
        # ("logo: CHAPTER ONE with decorative flourish"). Either one opens a chapter.
        if is_chapter_marker(el.text, chapter_re):
            skipping_back_matter = False
            title, consumed_through = _collect_heading_title(
                elements,
                idx,
                chapter_re=chapter_re,
                fragmented_visual_pages=fragmented_visual_pages,
                absorb_orphan_title_text=True,
                allow_sentence=True,
            )
            previous_body_element = None
            previous_paragraph = None
            after_omitted_visual = False
            after_omitted_figure = False
            current_chapter = Chapter(title=title or chapter_heading_label(el.text) or "Chapter", page=el.page)
            current_section = None
            book.chapters.append(current_chapter)
            continue
        if _ends_chapter_body(el.text):
            skipping_back_matter = True
            book.dropped_nontext["back_matter"] = (
                book.dropped_nontext.get("back_matter", 0) + 1
            )
            continue
        if el.type == "heading":
            lines = heading_lines(el.text)
            if is_figure_caption(el.text):
                plain = plain_markup(el.text)
                if image_boxes.get(el.page) and current_chapter is not None:
                    bbox = image_boxes[el.page].pop(0)
                    _append_paragraph(
                        chapter=current_chapter,
                        section=current_section,
                        md=plain,
                        page=el.page,
                        figure={
                            "bbox": list(bbox) if bbox else None,
                            "path": None,
                            "crop_path": None,
                        },
                    )
                else:
                    note = _figure_caption_note(plain) if after_omitted_figure else None
                    if note and current_chapter is not None:
                        _append_paragraph(
                            chapter=current_chapter,
                            section=current_section,
                            md=note,
                            page=el.page,
                        )
                book.dropped_nontext["caption"] = book.dropped_nontext.get("caption", 0) + 1
                after_omitted_visual = True
                after_omitted_figure = False
                continue
            if not lines or _is_pure_visual_description(el.text):
                book.dropped_nontext["visual_heading"] = (
                    book.dropped_nontext.get("visual_heading", 0) + 1
                )
                after_omitted_visual = True
                continue
            elif skipping_back_matter or _ends_chapter_body(lines[0]):
                # Citation Notes and Review Questions run until the next chapter.
                skipping_back_matter = True
                book.dropped_nontext["back_matter"] = (
                    book.dropped_nontext.get("back_matter", 0) + 1
                )
                continue
            else:
                if _is_visual_heading(
                    el,
                    fragmented_visual_pages=fragmented_visual_pages,
                ):
                    note = _figure_caption_note(el.text) if after_omitted_figure else None
                    if note and current_chapter is not None:
                        _append_paragraph(
                            chapter=current_chapter,
                            section=current_section,
                            md=note,
                            page=el.page,
                        )
                    book.dropped_nontext["visual_heading"] = (
                        book.dropped_nontext.get("visual_heading", 0) + 1
                    )
                    # Like an omitted caption, a visual heading does not break
                    # the surrounding authored reading flow.
                    after_omitted_visual = True
                    after_omitted_figure = False
                    continue
                if _is_objectives_banner(el.text):
                    book.dropped_nontext["label"] = book.dropped_nontext.get("label", 0) + 1
                    previous_body_element = None
                    previous_paragraph = None
                    after_omitted_visual = False
                    after_omitted_figure = False
                    continue
                if _is_sentence_heading(el.text) and current_chapter is not None:
                    md = " ".join(lines)
                    if strip_markers:
                        md = strip_footnote_markers(md)
                    previous_paragraph = _append_paragraph(
                        chapter=current_chapter,
                        section=current_section,
                        md=md,
                        page=el.page,
                    )
                    previous_body_element = el
                    after_omitted_visual = False
                    after_omitted_figure = False
                    continue
                title, consumed_through = _collect_heading_title(
                    elements,
                    idx,
                    chapter_re=chapter_re,
                    fragmented_visual_pages=fragmented_visual_pages,
                    absorb_orphan_title_text=False,
                    allow_sentence=False,
                )
                previous_body_element = None
                previous_paragraph = None
                after_omitted_visual = False
                after_omitted_figure = False
                if not title:
                    book.dropped_nontext["visual_heading"] = (
                        book.dropped_nontext.get("visual_heading", 0) + 1
                    )
                    continue
                if _ends_chapter_body(title):
                    skipping_back_matter = True
                    book.dropped_nontext["back_matter"] = (
                        book.dropped_nontext.get("back_matter", 0) + 1
                    )
                    continue
                if current_chapter is None:  # safety net (shouldn't happen post-trim)
                    current_chapter = Chapter(title="(untitled)", page=el.page)
                    book.chapters.append(current_chapter)
                current_section = Section(title=title, page=el.page)
                current_chapter.sections.append(current_section)

        elif skipping_back_matter:
            book.dropped_nontext["back_matter"] = (
                book.dropped_nontext.get("back_matter", 0) + 1
            )
            continue

        elif el.type == "text":
            if _is_page_footnote(el):
                book.dropped_nontext["footnote"] = (
                    book.dropped_nontext.get("footnote", 0) + 1
                )
                # Page notes sit between halves of a sentence; keep continuity.
                continue
            if _is_objectives_banner(el.text):
                book.dropped_nontext["label"] = book.dropped_nontext.get("label", 0) + 1
                previous_body_element = None
                previous_paragraph = None
                after_omitted_visual = False
                after_omitted_figure = False
                continue
            md = el.md or el.text
            if _is_pure_visual_description(el.text) or _is_pure_visual_description(md):
                book.dropped_nontext["visual_description"] = (
                    book.dropped_nontext.get("visual_description", 0) + 1
                )
                after_omitted_visual = True
                continue
            if strip_markers:
                md = strip_footnote_markers(md)
            if not md.strip() or current_chapter is None:
                previous_body_element = None
                previous_paragraph = None
                after_omitted_visual = False
                continue
            if (
                previous_paragraph is not None
                and _PUNCT_FRAGMENT_RE.match(md.strip())
                and not _paragraph_looks_complete(previous_paragraph.md)
            ):
                previous_paragraph.md = _join_markdown(previous_paragraph.md, md)
                previous_body_element = el
                after_omitted_visual = False
                after_omitted_figure = False
                continue
            if _is_visual_description(
                el,
                fragmented_visual_pages=fragmented_visual_pages,
                explicit_visual_pages=explicit_visual_pages,
            ):
                book.dropped_nontext["visual_description"] = (
                    book.dropped_nontext.get("visual_description", 0) + 1
                )
                # Generated descriptions of omitted visuals are not source
                # prose and remain transparent to reading order.
                after_omitted_visual = True
                continue
            plain = plain_markup(el.text or md)
            if is_standalone_visual_caption(el.text or md) or is_figure_caption(plain):
                if is_figure_caption(plain) and image_boxes.get(el.page) and current_chapter is not None:
                    bbox = image_boxes[el.page].pop(0)
                    _append_paragraph(
                        chapter=current_chapter,
                        section=current_section,
                        md=plain,
                        page=el.page,
                        figure={
                            "bbox": list(bbox) if bbox else None,
                            "path": None,
                            "crop_path": None,
                        },
                    )
                else:
                    note_source = plain if is_figure_caption(plain) else (el.text or md)
                    note = _figure_caption_note(note_source) if after_omitted_figure else None
                    if note and current_chapter is not None:
                        _append_paragraph(
                            chapter=current_chapter,
                            section=current_section,
                            md=note,
                            page=el.page,
                        )
                book.dropped_nontext["caption"] = book.dropped_nontext.get("caption", 0) + 1
                # Captions for omitted visuals are transparent to continuity.
                # The note, when there is one, stays between the rejoined
                # sentence and the following paragraph. A caption alone does
                # not invent a figure for the next caption.
                after_omitted_visual = True
                after_omitted_figure = False
                continue
            if _is_source_note(md):
                book.dropped_nontext["reference"] = (
                    book.dropped_nontext.get("reference", 0) + 1
                )
                continue
            if after_omitted_visual and _looks_like_visual_credit(el.text or md):
                book.dropped_nontext["caption"] = (
                    book.dropped_nontext.get("caption", 0) + 1
                )
                continue
            if (
                previous_body_element is not None
                and previous_paragraph is not None
                and _continues_paragraph(previous_body_element, el)
            ):
                previous_paragraph.md = _join_markdown(previous_paragraph.md, md)
                previous_body_element = el
                continue

            parts = _split_epigraph_markdown(md)
            last_para: Paragraph | None = None
            for part in parts:
                last_para = _append_paragraph(
                    chapter=current_chapter,
                    section=current_section,
                    md=part,
                    page=el.page,
                )
            previous_body_element = el
            previous_paragraph = last_para
            after_omitted_visual = False
            after_omitted_figure = False

        else:  # code / image / list / etc
            list_md = (el.md or el.text or "").strip()
            if el.type == "list" and list_md and current_chapter is not None:
                _append_paragraph(
                    chapter=current_chapter,
                    section=current_section,
                    md=list_md,
                    page=el.page,
                )
                # A list is its own paragraph. It does not glue to either side.
                previous_body_element = None
                previous_paragraph = None
                after_omitted_visual = False
                after_omitted_figure = False
                continue
            shown = _visible_link(el)
            if shown and _is_kept_link(el) and current_chapter is not None:
                if (
                    previous_paragraph is not None
                    and not _paragraph_looks_complete(previous_paragraph.md)
                ):
                    previous_paragraph.md = _join_markdown(previous_paragraph.md, shown)
                else:
                    previous_paragraph = _append_paragraph(
                        chapter=current_chapter,
                        section=current_section,
                        md=shown,
                        page=el.page,
                    )
                previous_body_element = el
                after_omitted_visual = False
                after_omitted_figure = False
                continue
            book.dropped_nontext[el.type] = book.dropped_nontext.get(el.type, 0) + 1
            if el.type in _OMITTED_VISUAL_TYPES:
                after_omitted_visual = True
                after_omitted_figure = True
            else:
                previous_body_element = None
                previous_paragraph = None
                after_omitted_visual = False
                after_omitted_figure = False

    if pending_image_note is not None:
        place_image_note(elements[-1].page if elements else None)

    return book
