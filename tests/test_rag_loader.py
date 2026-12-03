import pytest

from backend.rag.loader import PdfLoadError, ScannedPdfError, clean_pages, load_pdf_pages
from rag_helpers import make_pdf, topic_text


def test_pages_are_extracted_with_their_number(tmp_path):
    make_pdf(tmp_path / "a.pdf", [topic_text("setback"), topic_text("meter")])

    pages = load_pdf_pages(tmp_path / "a.pdf")

    assert [p.number for p in pages] == [1, 2]
    assert "night setback" in pages[0].text
    assert "frozen" in pages[1].text


def test_repeated_header_and_page_numbers_are_removed(tmp_path):
    make_pdf(tmp_path / "a.pdf", [topic_text("setback"), topic_text("meter"), topic_text("outage")],
             header="ENERGY GUIDE - CONFIDENTIAL HEADER", page_numbers=True)

    pages = load_pdf_pages(tmp_path / "a.pdf")

    for page in pages:
        assert "CONFIDENTIAL HEADER" not in page.text
        assert not page.text.strip().endswith(str(page.number))


def test_nearly_empty_page_is_ignored(tmp_path):
    make_pdf(tmp_path / "a.pdf", [topic_text("setback"), "Title page", topic_text("meter")])

    assert [p.number for p in load_pdf_pages(tmp_path / "a.pdf")] == [1, 3]


def test_pdf_without_text_raises_scanned_error(tmp_path):
    make_pdf(tmp_path / "scan.pdf", ["", ""])

    with pytest.raises(ScannedPdfError):
        load_pdf_pages(tmp_path / "scan.pdf")


def test_unreadable_file_raises_load_error(tmp_path):
    (tmp_path / "broken.pdf").write_bytes(b"this is not a pdf")

    with pytest.raises(PdfLoadError):
        load_pdf_pages(tmp_path / "broken.pdf")


def test_word_cut_at_end_of_line_is_glued():
    text = "The inter-\nnational standard describes the checks. " * 6

    assert "international standard" in clean_pages([text], min_page_chars=10)[0]


def test_soft_line_wraps_are_joined_but_paragraph_breaks_are_kept():
    text = "This sentence continues\non the next line and ends here.\n\nA new paragraph starts here and is long enough."

    cleaned = clean_pages([text], min_page_chars=10)[0]

    assert "continues on the next line" in cleaned
    assert "\n\n" in cleaned


def test_short_pages_become_empty_and_unicode_is_normalized():
    cleaned = clean_pages(["too short", "ﬁnal ﬁgures " * 30], min_page_chars=50)

    assert cleaned[0] == ""
    assert "final figures" in cleaned[1]               # the ligature "ﬁ" was normalized


def test_footer_whose_page_number_changes_is_removed(tmp_path):
    pages = [topic_text("setback"), topic_text("meter"), topic_text("outage"), topic_text("meter")]
    make_pdf(tmp_path / "a.pdf", pages, footer_fmt="{n} Chapter 5")

    for page in load_pdf_pages(tmp_path / "a.pdf"):
        assert "Chapter 5" not in page.text


def test_header_with_changing_roman_numerals_is_removed(tmp_path):
    pages = [topic_text("setback"), topic_text("meter"), topic_text("outage"), topic_text("meter")]
    make_pdf(tmp_path / "a.pdf", pages, footer_fmt="Federal Metering Guidance | Page " + "{n}")

    for page in load_pdf_pages(tmp_path / "a.pdf"):
        assert "Federal Metering Guidance" not in page.text


def test_clean_pages_treats_roman_numerals_like_numbers():
    texts = [f"Metering Guidance | Page {roman}\n" + ("Useful content about meters and readings. " * 10)
             for roman in ("iii", "iv", "v", "vi")]

    cleaned = clean_pages(texts, min_page_chars=50)

    assert all("Metering Guidance" not in text for text in cleaned)
    assert all("Useful content" in text for text in cleaned)


def test_a_real_sentence_repeated_rarely_is_not_removed():
    texts = ["Check the meter. " * 15, "Another page about schedules. " * 10 + "\nCheck the meter.",
             "A third page about outages. " * 10, "A fourth page about setbacks. " * 10]

    cleaned = clean_pages(texts, min_page_chars=50)

    assert "Check the meter." in cleaned[1]
