from app.db.session import admin_engine, engine


def test_engines_hide_sql_parameters():
    assert engine.sync_engine.hide_parameters is True
    assert admin_engine.sync_engine.hide_parameters is True
