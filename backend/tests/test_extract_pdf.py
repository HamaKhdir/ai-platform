import pytest

from app.services import extract
from app.services.extract import ExtractError, extract_pdf
from tests.pdf_factory import make_pdf

TEXT = "Office opens at nine in the morning every weekday"


def test_extracts_selectable_text():
    assert TEXT in extract_pdf(make_pdf(TEXT))


def test_garbage_bytes_are_unreadable():
    with pytest.raises(ExtractError, match="unreadable"):
        extract_pdf(b"this is not a pdf")


def test_a_pdf_without_text_is_reported_as_having_no_selectable_text():
    with pytest.raises(ExtractError, match="no selectable text"):
        extract_pdf(make_pdf(""))


def test_the_page_limit_is_enforced(monkeypatch):
    monkeypatch.setattr(extract, "MAX_PDF_PAGES", 0)
    with pytest.raises(ExtractError, match="too many pages"):
        extract_pdf(make_pdf(TEXT))


def test_errors_carry_a_machine_readable_code(monkeypatch):
    with pytest.raises(ExtractError) as scanned:
        extract_pdf(make_pdf(""))
    assert scanned.value.code == "scanned_pdf"
    monkeypatch.setattr(extract, "MAX_PDF_PAGES", 0)
    with pytest.raises(ExtractError) as many:
        extract_pdf(make_pdf(TEXT))
    assert many.value.code == "too_many_pages"
    with pytest.raises(ExtractError) as bad:
        extract_pdf(b"not a pdf")
    assert bad.value.code == "unreadable"
