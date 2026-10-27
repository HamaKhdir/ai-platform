import io
import zipfile

import pytest

from app.services import extract
from app.services.extract import ExtractError, extract_docx

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def make_docx(body: str, part: str = "word/document.xml") -> bytes:
    xml = f'<?xml version="1.0"?><w:document xmlns:w="{W}"><w:body>{body}</w:body></w:document>'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(part, xml)
    return buf.getvalue()


def para(*runs: str) -> str:
    return "<w:p>" + "".join(f"<w:r><w:t>{r}</w:t></w:r>" for r in runs) + "</w:p>"


def test_extracts_paragraphs_in_order_and_joins_runs():
    data = make_docx(para("Hello ", "world") + para("") + para("Second"))
    assert extract_docx(data) == "Hello world\nSecond"


def test_not_a_zip_is_rejected():
    with pytest.raises(ExtractError):
        extract_docx(b"this is not a zip")


def test_zip_without_document_part_is_rejected():
    with pytest.raises(ExtractError):
        extract_docx(make_docx(para("x"), part="word/other.xml"))


def test_unpacked_size_limit_is_enforced(monkeypatch):
    monkeypatch.setattr(extract, "MAX_UNZIPPED_BYTES", 50)
    with pytest.raises(ExtractError, match="declared size"):
        extract_docx(make_docx(para("x" * 200)))


def test_entity_expansion_is_rejected():
    bomb = (
        '<?xml version="1.0"?><!DOCTYPE d [<!ENTITY a "boom">]>'
        f'<w:document xmlns:w="{W}"><w:body>{para("&a;")}</w:body></w:document>'
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/document.xml", bomb)
    with pytest.raises(ExtractError):
        extract_docx(buf.getvalue())


def test_read_limit_holds_even_if_header_check_is_bypassed(monkeypatch):
    data = make_docx(para("x" * 200))
    monkeypatch.setattr(extract, "MAX_UNZIPPED_BYTES", 50)
    real = zipfile.ZipFile(io.BytesIO(data))
    monkeypatch.setattr(extract, "_open_docx", lambda _d: real)
    with pytest.raises(ExtractError, match="too large"):
        extract_docx(data)
