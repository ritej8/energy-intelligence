import re

import pytest

from backend.rag.chunker import chunk_pages
from backend.rag.loader import Page

PARAGRAPH = "Check the electrical supply logs of the site for power cuts and planned shutdowns. "


def long_text(n_paragraphs=8, repeat=4):
    return "\n\n".join((PARAGRAPH * repeat).strip() + f" Paragraph {i}." for i in range(n_paragraphs))


def test_no_chunk_exceeds_max_chars():
    chunks = chunk_pages("doc01", [Page(1, long_text())], max_chars=500, overlap_chars=80)

    assert len(chunks) > 3
    assert all(len(c.text) <= 500 for c in chunks)


def test_a_chunk_never_crosses_a_page():
    pages = [Page(1, "First page sentence. " * 15), Page(2, "Second page sentence. " * 15)]

    chunks = chunk_pages("doc01", pages, max_chars=300)

    assert {c.page for c in chunks} == {1, 2}
    assert all("Second" not in c.text for c in chunks if c.page == 1)
    assert all("First" not in c.text for c in chunks if c.page == 2)


def test_ids_are_stable_unique_and_ordered():
    pages = [Page(3, long_text())]

    first = chunk_pages("doc07", pages, max_chars=400)
    second = chunk_pages("doc07", pages, max_chars=400)

    assert [c.chunk_id for c in first] == [c.chunk_id for c in second]
    assert len({c.chunk_id for c in first}) == len(first)
    assert first[0].chunk_id == "doc07-p0003-c00"
    assert first[1].chunk_id == "doc07-p0003-c01"


def test_overlap_repeats_the_end_of_the_previous_chunk():
    chunks = chunk_pages("doc01", [Page(1, long_text(10))], max_chars=500, overlap_chars=100)

    for previous, current in zip(chunks, chunks[1:]):
        first_words = current.text.split()[:4]
        assert " ".join(first_words) in previous.text


def test_no_overlap_when_disabled():
    chunks = chunk_pages("doc01", [Page(1, long_text(10))], max_chars=500, overlap_chars=0)

    for previous, current in zip(chunks, chunks[1:]):
        assert not previous.text.endswith(current.text[:40])


def test_huge_paragraph_is_split_by_sentences_then_words():
    sentences = "This is a sentence about meters. " * 100
    no_punctuation = "word " * 400

    for text in (sentences, no_punctuation):
        chunks = chunk_pages("doc01", [Page(1, text)], max_chars=300, overlap_chars=0)
        assert len(chunks) > 3
        assert all(len(c.text) <= 300 for c in chunks)


def test_tiny_last_piece_is_merged_into_the_previous_chunk():
    text = ("A" * 40 + " ") * 20 + "\n\nShort tail."

    chunks = chunk_pages("doc01", [Page(1, text)], max_chars=1000, overlap_chars=0, min_chars=150)

    assert not any(c.text == "Short tail." for c in chunks)
    assert chunks[-1].text.endswith("Short tail.")


def test_empty_text_gives_no_chunks_and_small_max_is_refused():
    assert chunk_pages("doc01", [Page(1, "   ")]) == []
    with pytest.raises(ValueError):
        chunk_pages("doc01", [Page(1, "text")], max_chars=50)


def test_all_words_are_kept():
    text = long_text(5)

    chunks = chunk_pages("doc01", [Page(1, text)], max_chars=400, overlap_chars=0)

    original = re.findall(r"\w+", text)
    rebuilt = re.findall(r"\w+", " ".join(c.text for c in chunks))
    assert original == rebuilt


def test_overlap_is_dropped_when_it_would_push_a_chunk_above_max_chars():
    paragraph = ("word " * 59).strip() + " xxxx"                # 299 characters: no room left for an overlap
    assert len(paragraph) == 299
    text = "\n\n".join([paragraph] * 6)

    chunks = chunk_pages("doc01", [Page(1, text)], max_chars=300, overlap_chars=100)

    assert len(chunks) >= 6
    assert all(len(c.text) <= 300 for c in chunks)
