# ruff: noqa: F811
from sqlalchemy import text

from app.api.documents import MAX_FILE_BYTES
from tests.test_documents import app_client, auth, seed  # noqa: F401


def _files(name="a.txt", data=b"hello world", ctype="text/plain"):
    return {"file": (name, data, ctype)}


async def _title(db_session, doc_id):
    row = (await db_session.execute(text("SELECT title FROM documents WHERE id = :i"), {"i": doc_id})).one()
    return row.title


async def test_txt_upload_uses_the_file_name_as_title(app_client, db_session):
    _, c = app_client
    t1, _, u = await seed(db_session)
    r = await c.post("/documents/file", files=_files("Policy.txt"), headers=auth(u, t1))
    assert r.status_code == 201
    assert await _title(db_session, r.json()["id"]) == "Policy"


async def test_md_upload_prefers_the_form_title(app_client, db_session):
    _, c = app_client
    t1, _, u = await seed(db_session)
    r = await c.post("/documents/file", files=_files("n.md", b"# Hi"), data={"title": "  Handbook  "},
                     headers=auth(u, t1))
    assert r.status_code == 201
    assert await _title(db_session, r.json()["id"]) == "Handbook"


async def test_unsupported_suffix_is_415(app_client, db_session):
    _, c = app_client
    t1, _, u = await seed(db_session)
    r = await c.post("/documents/file", files=_files("a.pdf", b"%PDF"), headers=auth(u, t1))
    assert r.status_code == 415


async def test_oversized_file_is_413(app_client, db_session):
    _, c = app_client
    t1, _, u = await seed(db_session)
    r = await c.post("/documents/file", files=_files("big.txt", b"a" * (MAX_FILE_BYTES + 1)),
                     headers=auth(u, t1))
    assert r.status_code == 413


async def test_binary_named_txt_and_empty_files_are_422(app_client, db_session):
    _, c = app_client
    t1, _, u = await seed(db_session)
    bad = await c.post("/documents/file", files=_files("x.txt", b"\xff\xfe\x00\x80"), headers=auth(u, t1))
    empty = await c.post("/documents/file", files=_files("e.txt", b"   \n"), headers=auth(u, t1))
    assert bad.status_code == 422 and empty.status_code == 422


async def test_member_is_403_and_no_token_is_401(app_client, db_session):
    _, c = app_client
    t1, _, u = await seed(db_session, role="member")
    assert (await c.post("/documents/file", files=_files(), headers=auth(u, t1))).status_code == 403
    assert (await c.post("/documents/file", files=_files())).status_code == 401


async def test_file_size_limit_is_separate_from_char_limit(app_client, db_session, monkeypatch):
    from app.api import documents as docs

    monkeypatch.setattr(docs, "MAX_FILE_BYTES", 10)
    _, c = app_client
    t1, _, u = await seed(db_session)
    r = await c.post("/documents/file", files=_files("a.txt", b"x" * 11), headers=auth(u, t1))
    assert r.status_code == 413
    assert (await c.post("/documents/file", files=_files("b.txt", b"x" * 10), headers=auth(u, t1))).status_code == 201


async def test_docx_upload_extracts_text_and_uses_file_name(app_client, db_session):
    from tests.test_extract import make_docx, para

    _, c = app_client
    t1, _, u = await seed(db_session)
    data = make_docx(para("Office opens at 9am"))
    r = await c.post("/documents/file", files=_files("Hours.docx", data), headers=auth(u, t1))
    assert r.status_code == 201
    assert await _title(db_session, r.json()["id"]) == "Hours"
    row = (await db_session.execute(text("SELECT content FROM chunks WHERE document_id = :i"),
                                    {"i": r.json()["id"]})).first()
    assert row is not None and "Office opens at 9am" in row.content


async def test_bad_or_empty_docx_is_422(app_client, db_session):
    from tests.test_extract import make_docx, para

    _, c = app_client
    t1, _, u = await seed(db_session)
    bad = await c.post("/documents/file", files=_files("x.docx", b"not a zip"), headers=auth(u, t1))
    empty = await c.post("/documents/file", files=_files("e.docx", make_docx(para(""))), headers=auth(u, t1))
    assert bad.status_code == 422 and empty.status_code == 422
