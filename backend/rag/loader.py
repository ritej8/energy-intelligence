"""PDF to clean pages of text."""

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader


class PdfLoadError(Exception):
    """The PDF could not be read."""


class ScannedPdfError(PdfLoadError):
    """The PDF has no usable text (probably scanned images)."""


@dataclass(frozen=True)
class Page:
    number: int          # page number in the PDF file (starting at 1), not the number printed on the page
    text: str


ROMAN_NUMERAL = r"(?:[ivxlcdm]{1,12})"
PAGE_NUMBER_LINE = re.compile(
    rf"^\s*(?:page\s*)?(?:\d{{1,4}}|{ROMAN_NUMERAL})(?:\s*(?:of|/|sur)\s*(?:\d{{1,4}}|{ROMAN_NUMERAL}))?\s*$",
    re.IGNORECASE,
)


def _varying_line_key(line: str) -> str:
    """Turn changing Arabic/Roman page numbers into one stable key for repeated header/footer detection."""
    key = re.sub(r"\b\d{1,4}\b", "<page>", line)
    key = re.sub(rf"\b{ROMAN_NUMERAL}\b", "<page>", key, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", key).strip()


def clean_pages(raw_texts: list[str], min_page_chars=200, repeat_ratio=0.4, max_line_chars=80) -> list[str]:
    """Clean the text of every page. Pages that end up too short become empty strings."""
    texts = []
    for raw in raw_texts:
        text = unicodedata.normalize("NFKC", raw or "")
        text = re.sub(r"(?<=[A-Za-zÀ-ÿ])-\n(?=[a-zà-ÿ])", "", text)          # glue words cut at the end of a line
        text = "\n".join(re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines())
        texts.append(text)

    # headers and footers: short lines repeated on many pages (needs at least 3 pages to be meaningful)
    if len(texts) >= 3:
        counts = Counter()
        varying_keys: dict[str, set[int]] = {}
        for page_index, text in enumerate(texts):
            for line in set(text.splitlines()):
                if not line or len(line) > max_line_chars:
                    continue
                counts[line] += 1
                key = _varying_line_key(line)
                varying_keys.setdefault(key, set()).add(page_index)
        repeated = {line for line, n in counts.items() if n / len(texts) >= repeat_ratio}
        repeated_keys = {key for key, pages in varying_keys.items()
                         if len(pages) / len(texts) >= repeat_ratio and key != ""}
    else:
        repeated = set()
        repeated_keys = set()

    cleaned = []
    for text in texts:
        lines = [ln for ln in text.splitlines()
                 if ln not in repeated
                 and _varying_line_key(ln) not in repeated_keys
                 and not PAGE_NUMBER_LINE.match(ln)]
        text = "\n".join(lines)
        text = re.sub(r"(?<![.!?:;])\n(?=[a-zà-ÿ0-9(])", " ", text)             # join soft line wraps
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
        cleaned.append(text if len(text) >= min_page_chars else "")
    return cleaned


def load_pdf_pages(path, min_page_chars=200, repeat_ratio=0.4) -> list[Page]:
    """Read a PDF and return its pages that contain enough text.

    Raises ScannedPdfError when no page has usable text, and PdfLoadError when the file cannot be read.
    """
    path = Path(path)
    try:
        reader = PdfReader(str(path))
        raw = [page.extract_text() or "" for page in reader.pages]
    except Exception as exc:                                    # pypdf raises several kinds of errors
        raise PdfLoadError(f"cannot read {path.name} ({type(exc).__name__})") from None

    pages = [Page(number=i, text=t) for i, t in
             enumerate(clean_pages(raw, min_page_chars, repeat_ratio), start=1) if t]
    if not pages:
        raise ScannedPdfError(f"{path.name} has no usable text (scanned document?)")
    return pages
