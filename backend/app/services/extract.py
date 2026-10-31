import io
import zipfile

MAX_UNZIPPED_BYTES = 20 * 1024 * 1024
MAX_ENTRIES = 2000
DOCX_PART = "word/document.xml"


class ExtractError(ValueError):
    """The file cannot be turned into text safely."""

    def __init__(self, message: str, code: str = "unreadable"):
        super().__init__(message)
        self.code = code


def _open_docx(data: bytes) -> zipfile.ZipFile:
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise ExtractError("not a valid docx file") from None
    infos = zf.infolist()
    if len(infos) > MAX_ENTRIES:
        raise ExtractError("docx has too many parts")
    if sum(i.file_size for i in infos) > MAX_UNZIPPED_BYTES:
        raise ExtractError("docx is too large by its declared size")
    if DOCX_PART not in zf.namelist():
        raise ExtractError("docx has no document part")
    return zf


def extract_docx(data: bytes) -> str:
    from defusedxml import ElementTree as ET
    from defusedxml.common import DefusedXmlException

    zf = _open_docx(data)
    with zf.open(DOCX_PART) as fh:
        raw = fh.read(MAX_UNZIPPED_BYTES + 1)
    if len(raw) > MAX_UNZIPPED_BYTES:
        raise ExtractError("docx is too large when unpacked")
    try:
        root = ET.fromstring(raw)
    except (ET.ParseError, DefusedXmlException):
        raise ExtractError("docx xml is invalid or unsafe") from None
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    paras = ("".join(t.text or "" for t in p.iter(ns + "t")) for p in root.iter(ns + "p"))
    return "\n".join(x for x in paras if x.strip())


MAX_PDF_PAGES = 200
MIN_CHARS_PER_PAGE = 20


def extract_pdf(data: bytes) -> str:
    from pdfminer.high_level import extract_text
    from pdfminer.pdfdocument import PDFPasswordIncorrect
    from pdfminer.pdfpage import PDFPage
    from pdfminer.pdfparser import PDFSyntaxError

    try:
        pages = sum(1 for _ in PDFPage.get_pages(io.BytesIO(data), caching=False))
        if pages == 0:
            raise ExtractError("pdf has no pages")
        if pages > MAX_PDF_PAGES:
            raise ExtractError("pdf has too many pages", "too_many_pages")
        text = extract_text(io.BytesIO(data))
    except ExtractError:
        raise
    except (PDFSyntaxError, PDFPasswordIncorrect, ValueError, KeyError, TypeError):
        raise ExtractError("pdf is unreadable or protected") from None
    if len(text.strip()) < MIN_CHARS_PER_PAGE * pages:
        raise ExtractError("pdf has no selectable text", "scanned_pdf")
    return text
