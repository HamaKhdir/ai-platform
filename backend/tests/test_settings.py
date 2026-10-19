from app.core.config import get_settings


def test_tests_use_the_test_database():
    assert get_settings().postgres_db == "ai_platform_test"
