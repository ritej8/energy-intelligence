"""Pages to passages (chunks). A chunk never crosses a page, so its page number is exact."""

import re
from dataclasses import dataclass

from backend.rag.loader import Page


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    doc_id: str
    page: int
    index: int
    text: str


def _split_long(paragraph: str, max_chars: int) -> list[str]:
    """Split a paragraph longer than max_chars: by sentences, and by words as a last resort."""
    pieces, current = [], ""
    for sentence in re.split(r"(?<=[.!?])\s+", paragraph):
        units = [sentence]
        if len(sentence) > max_chars:                               # one huge sentence: cut by words
            units, buf = [], ""
            for word in sentence.split():
                if buf and len(buf) + 1 + len(word) > max_chars:
                    units.append(buf)
                    buf = word
                else:
                    buf = f"{buf} {word}".strip()
            if buf:
                units.append(buf)
        for unit in units:
            if current and len(current) + 1 + len(unit) > max_chars:
                pieces.append(current)
                current = unit
            else:
                current = f"{current} {unit}".strip()
    if current:
        pieces.append(current)
    return pieces


def _overlap_tail(text: str, overlap_chars: int) -> str:
    """The last overlap_chars characters of text, starting at a word boundary."""
    if overlap_chars <= 0 or len(text) <= overlap_chars * 2:
        return ""
    tail = text[-overlap_chars:]
    cut = tail.find(" ")
    return tail[cut + 1:] if cut != -1 else ""


def _chunk_text(text: str, max_chars: int, overlap_chars: int, min_chars: int) -> list[str]:
    pieces = []
    for paragraph in (p.strip() for p in re.split(r"\n\s*\n", text)):
        if paragraph:
            pieces.extend([paragraph] if len(paragraph) <= max_chars else _split_long(paragraph, max_chars))

    chunks, current = [], ""
    for piece in pieces:
        if not current:
            current = piece
        elif len(current) + 2 + len(piece) <= max_chars:
            current = f"{current}\n\n{piece}"
        else:
            chunks.append(current)
            tail = _overlap_tail(current, overlap_chars)
            room = max_chars - len(piece) - 2
            tail = tail[-room:] if 0 < room < len(tail) else tail
            tail = tail[tail.find(" ") + 1:] if 0 < room < len(tail) and " " in tail else tail
            current = f"{tail}\n\n{piece}" if tail and len(tail) + 2 + len(piece) <= max_chars else piece
    if current:
        chunks.append(current)

    if len(chunks) >= 2 and len(chunks[-1]) < min_chars and len(chunks[-2]) + 2 + len(chunks[-1]) <= max_chars:
        chunks[-2:] = [f"{chunks[-2]}\n\n{chunks[-1]}"]
    return chunks


def chunk_pages(doc_id: str, pages: list[Page], max_chars=1200, overlap_chars=150, min_chars=150) -> list[Chunk]:
    """Cut pages into chunks of at most max_chars characters, page by page.

    A chunk starts with the end of the previous chunk of the same page (overlap) so a sentence cut
    at the boundary can still be found. Ids are stable: same input, same ids.
    """
    if max_chars < 100:
        raise ValueError("max_chars must be at least 100")
    chunks = []
    for page in pages:
        for index, text in enumerate(_chunk_text(page.text, max_chars, overlap_chars, min_chars)):
            chunks.append(Chunk(chunk_id=f"{doc_id}-p{page.number:04d}-c{index:02d}", doc_id=doc_id,
                                page=page.number, index=index, text=text))
    return chunks
