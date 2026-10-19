import os

import pytest

# پێش import ی ئەپ: تێستەکان هەمیشە لەسەر داتابەیسی تێست ڕادەکەن
os.environ["POSTGRES_DB"] = "ai_platform_test"

from app.core.config import get_settings  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _require_test_database():
    name = get_settings().postgres_db
    if not name.endswith("_test"):
        pytest.exit(
            f"Refusing to run tests against database '{name}': "
            "its name must end with '_test'",
            returncode=2,
        )
