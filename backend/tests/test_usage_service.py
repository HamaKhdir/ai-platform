from sqlalchemy import text

from app.models import Tenant
from app.services import usage
from app.services.usage import add_tokens, release_question, reserve_question


async def _tenant(s, slug="one"):
    t = Tenant(name=slug, slug=slug)
    s.add(t)
    await s.flush()
    return t


async def _row(s, tenant_id):
    q = "SELECT questions, llm_prompt_tokens AS p, llm_completion_tokens AS c FROM usage WHERE tenant_id = :t"
    return (await s.execute(text(q), {"t": str(tenant_id)})).one()


async def test_reserve_counts_up_to_the_limit_then_refuses(db_session):
    t = await _tenant(db_session)
    assert [await reserve_question(db_session, t.id, 2) for _ in range(3)] == [True, True, False]
    assert (await _row(db_session, t.id)).questions == 2


async def test_release_gives_one_question_back_and_never_goes_negative(db_session):
    t = await _tenant(db_session)
    assert await reserve_question(db_session, t.id, 5)
    await release_question(db_session, t.id)
    await release_question(db_session, t.id)
    assert (await _row(db_session, t.id)).questions == 0


async def test_tokens_accumulate_on_the_reserved_row(db_session):
    t = await _tenant(db_session)
    await reserve_question(db_session, t.id, 5)
    await add_tokens(db_session, t.id, 10, 4)
    await add_tokens(db_session, t.id, 1, 1)
    row = await _row(db_session, t.id)
    assert (row.p, row.c) == (11, 5)


async def test_budgets_are_per_tenant_and_per_month(db_session, monkeypatch):
    from datetime import date

    a, b = await _tenant(db_session, "a"), await _tenant(db_session, "b")
    assert await reserve_question(db_session, a.id, 1)
    assert not await reserve_question(db_session, a.id, 1)
    assert await reserve_question(db_session, b.id, 1)
    monkeypatch.setattr(usage, "current_month", lambda: date(2099, 1, 1))
    assert await reserve_question(db_session, a.id, 1)
