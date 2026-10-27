# ruff: noqa: F811
from datetime import date

from app.api.usage import router  # noqa: F401
from app.models import Usage
from app.services.usage import current_month
from tests.test_documents import app_client, auth, seed  # noqa: F401


async def test_empty_month_reports_zero_and_the_limit(app_client, db_session):
    app, c = app_client
    app.include_router(router)
    t1, _, u = await seed(db_session)
    r = await c.get("/usage", headers=auth(u, t1))
    assert r.status_code == 200
    body = r.json()
    assert (body["questions"], body["prompt_tokens"], body["completion_tokens"]) == (0, 0, 0)
    assert body["limit"] == 500 and body["month"] == current_month().isoformat()


async def test_reports_this_months_numbers_only(app_client, db_session):
    app, c = app_client
    app.include_router(router)
    t1, _, u = await seed(db_session)
    db_session.add_all([
        Usage(tenant_id=t1.id, month=current_month(), questions=42, llm_prompt_tokens=7, llm_completion_tokens=3),
        Usage(tenant_id=t1.id, month=date(2020, 1, 1), questions=999),
    ])
    await db_session.commit()
    body = (await c.get("/usage", headers=auth(u, t1))).json()
    assert (body["questions"], body["prompt_tokens"], body["completion_tokens"]) == (42, 7, 3)


async def test_other_tenants_usage_is_hidden(app_client, db_session):
    app, c = app_client
    app.include_router(router)
    t1, t2, u = await seed(db_session)
    db_session.add(Usage(tenant_id=t2.id, month=current_month(), questions=77))
    await db_session.commit()
    assert (await c.get("/usage", headers=auth(u, t1))).json()["questions"] == 0


async def test_member_is_403_and_no_token_is_401(app_client, db_session):
    app, c = app_client
    app.include_router(router)
    t1, _, u = await seed(db_session, role="member")
    assert (await c.get("/usage", headers=auth(u, t1))).status_code == 403
    assert (await c.get("/usage")).status_code == 401
