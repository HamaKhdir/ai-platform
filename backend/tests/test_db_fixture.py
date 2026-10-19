from sqlalchemy import text

from app.models import Tenant


async def test_db_session_uses_test_database(db_session):
    name = (await db_session.execute(text("SELECT current_database()"))).scalar_one()
    assert name == "ai_platform_test"


async def test_writes_a_row_and_commits(db_session):
    db_session.add(Tenant(name="Fixture Co", slug="fixture-co"))
    await db_session.commit()

    count = (await db_session.execute(text("SELECT count(*) FROM tenants"))).scalar_one()
    assert count == 1


async def test_table_is_empty_again_after_previous_test(db_session):
    count = (await db_session.execute(text("SELECT count(*) FROM tenants"))).scalar_one()
    assert count == 0
