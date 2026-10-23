from sqlalchemy import text

from app.models import Chunk, Document, Tenant

DIM = 1536


def vec(i: int) -> list[float]:
    v = [0.0] * DIM
    v[i % DIM] = 1.0
    return v


def lit(v: list[float]) -> str:
    return "[" + ",".join(str(x) for x in v) + "]"


async def seed(s, n1=3, n2=5):
    t1, t2 = Tenant(name="One", slug="one"), Tenant(name="Two", slug="two")
    s.add_all([t1, t2])
    await s.flush()
    d1 = Document(tenant_id=t1.id, title="d1")
    d2 = Document(tenant_id=t2.id, title="d2")
    s.add_all([d1, d2])
    await s.flush()
    for i in range(n1):
        s.add(Chunk(tenant_id=t1.id, document_id=d1.id, position=i,
                    content=f"one-{i}", embedding=vec(i), embedding_model="t"))
    for i in range(n2):
        s.add(Chunk(tenant_id=t2.id, document_id=d2.id, position=i,
                    content=f"two-{i}", embedding=vec(i + 10), embedding_model="t"))
    await s.flush()
    return t1, t2, d1, d2


async def as_runtime(s, tenant_id=None):
    await s.execute(text("SET LOCAL ROLE app_runtime"))
    if tenant_id is not None:
        q = text("SELECT set_config('app.current_tenant', :t, true)")
        await s.execute(q, {"t": str(tenant_id)})


async def count(s, table="chunks"):
    q = text(f"SELECT count(*) FROM {table}")
    return (await s.execute(q)).scalar_one()


async def test_no_tenant_sees_no_chunks(db_session):
    await seed(db_session)
    await as_runtime(db_session)
    assert await count(db_session) == 0
    assert await count(db_session, "documents") == 0
    await db_session.rollback()


async def test_tenant_sees_only_its_own_chunks(db_session):
    t1, _, _, _ = await seed(db_session)
    await as_runtime(db_session, t1.id)
    assert await count(db_session) == 3
    q = text("SELECT DISTINCT content FROM chunks WHERE content LIKE 'two-%'")
    assert (await db_session.execute(q)).all() == []
    await db_session.rollback()


async def test_insert_for_other_tenant_is_rejected(db_session):
    import pytest
    from sqlalchemy.exc import DBAPIError

    t1, t2, _, d2 = await seed(db_session)
    await as_runtime(db_session, t1.id)
    q = text(
        "INSERT INTO chunks (id, tenant_id, document_id, position, content, "
        "embedding, embedding_model) VALUES (gen_random_uuid(), :t, :d, 99, 'x', "
        "CAST(:e AS vector), 'm')"
    )
    with pytest.raises(DBAPIError) as e:
        await db_session.execute(q, {"t": t2.id, "d": d2.id, "e": lit(vec(0))})
    assert "row-level security" in str(e.value.orig)
    await db_session.rollback()


async def test_deleting_document_cascades_to_chunks(db_session):
    _, _, d1, _ = await seed(db_session)
    assert await count(db_session) == 8
    await db_session.execute(text("DELETE FROM documents WHERE id = :i"), {"i": d1.id})
    assert await count(db_session) == 5
    await db_session.rollback()


async def test_exact_search_small_tenant_finds_all_own(db_session):
    t1, _, _, _ = await seed(db_session, n1=3, n2=200)
    await as_runtime(db_session, t1.id)
    q = text(
        "SELECT content FROM chunks "
        "ORDER BY embedding <=> CAST(:q AS vector) LIMIT 10"
    )
    rows = (await db_session.execute(q, {"q": lit(vec(0))})).all()
    got = [r[0] for r in rows]
    assert sorted(got) == ["one-0", "one-1", "one-2"]
    assert got[0] == "one-0"
    await db_session.rollback()


async def test_empty_setting_on_same_connection_sees_no_chunks(db_engine):
    async with db_engine.connect() as conn:
        await conn.execute(text("TRUNCATE chunks, documents, refresh_tokens, users, tenants"))
        await conn.commit()
        async with conn.begin():
            tid = (await conn.execute(text(
                "INSERT INTO tenants (id, name, slug) "
                "VALUES (gen_random_uuid(), 'T', 't') RETURNING id"))).scalar_one()
            did = (await conn.execute(text(
                "INSERT INTO documents (id, tenant_id, title) "
                "VALUES (gen_random_uuid(), :t, 'd') RETURNING id"), {"t": tid})).scalar_one()
            await conn.execute(text(
                "INSERT INTO chunks (id, tenant_id, document_id, position, content, "
                "embedding, embedding_model) VALUES (gen_random_uuid(), :t, :d, 0, 'x', "
                "CAST(:e AS vector), 'm')"), {"t": tid, "d": did, "e": lit(vec(0))})
        async with conn.begin():
            await conn.execute(text("SET LOCAL ROLE app_runtime"))
            await conn.execute(text("SELECT set_config('app.current_tenant', :t, true)"),
                               {"t": str(tid)})
            assert (await conn.execute(text("SELECT count(*) FROM chunks"))).scalar_one() == 1
        async with conn.begin():
            raw = (await conn.execute(text(
                "SELECT current_setting('app.current_tenant', true)"))).scalar_one()
            assert raw == ""
            await conn.execute(text("SET LOCAL ROLE app_runtime"))
            assert (await conn.execute(text("SELECT count(*) FROM chunks"))).scalar_one() == 0
        await conn.execute(text("TRUNCATE chunks, documents, refresh_tokens, users, tenants"))
        await conn.commit()
