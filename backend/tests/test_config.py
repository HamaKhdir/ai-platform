import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings

BASE = dict(
    postgres_user="u",
    postgres_password="not-a-real-password",
    postgres_db="d",
    app_runtime_password="not-a-real-runtime-password",
    redis_password="not-a-real-redis-password",
    openai_api_key="not-a-real-openai-key",
    app_env="dev",
)


def test_settings_require_jwt_secret(monkeypatch):
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None, **BASE)

    fields = {e["loc"][0] for e in exc_info.value.errors()}
    assert fields == {"jwt_secret"}


def test_settings_accept_jwt_secret_and_hide_it(monkeypatch):
    monkeypatch.delenv("JWT_SECRET", raising=False)
    s = Settings(_env_file=None, jwt_secret="not-a-real-jwt-secret-for-tests", **BASE)

    assert isinstance(s.jwt_secret, SecretStr)
    assert "not-a-real-jwt-secret-for-tests" not in repr(s)
    assert s.jwt_secret.get_secret_value() == "not-a-real-jwt-secret-for-tests"


def test_settings_require_app_runtime_password(monkeypatch):
    monkeypatch.delenv("APP_RUNTIME_PASSWORD", raising=False)
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            jwt_secret="not-a-real-jwt-secret-for-tests",
            **{k: v for k, v in BASE.items() if k != "app_runtime_password"},
        )

    fields = {e["loc"][0] for e in exc_info.value.errors()}
    assert fields == {"app_runtime_password"}


def test_settings_require_redis_password(monkeypatch):
    monkeypatch.delenv("REDIS_PASSWORD", raising=False)
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            jwt_secret="not-a-real-jwt-secret-for-tests",
            **{k: v for k, v in BASE.items() if k != "redis_password"},
        )

    fields = {e["loc"][0] for e in exc_info.value.errors()}
    assert fields == {"redis_password"}


def test_settings_require_openai_api_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            jwt_secret="not-a-real-jwt-secret-for-tests",
            **{k: v for k, v in BASE.items() if k != "openai_api_key"},
        )

    fields = {e["loc"][0] for e in exc_info.value.errors()}
    assert fields == {"openai_api_key"}


def test_settings_require_app_env(monkeypatch):
    monkeypatch.delenv("APP_ENV", raising=False)
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            jwt_secret="not-a-real-jwt-secret-for-tests",
            **{k: v for k, v in BASE.items() if k != "app_env"},
        )
    assert {e["loc"][0] for e in exc_info.value.errors()} == {"app_env"}


def test_fake_embedder_is_rejected_in_prod():
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            jwt_secret="not-a-real-jwt-secret-for-tests",
            **{
                **BASE, "app_env": "prod", "login_returns_tokens": False,
                "file_store": "azure", "embedder_provider": "fake",
            },
        )
    Settings(
        _env_file=None,
        jwt_secret="not-a-real-jwt-secret-for-tests",
        **{**BASE, "app_env": "dev", "embedder_provider": "fake"},
    )


def _settings(**over):
    return Settings(
        _env_file=None,
        jwt_secret="not-a-real-jwt-secret-for-tests",
        **{**BASE, **over},
    )


def test_forwarded_allow_ips_defaults_to_localhost_only():
    assert _settings().forwarded_allow_ips == "127.0.0.1"


def test_wildcard_forwarded_ips_rejected_in_prod_but_not_dev():
    with pytest.raises(ValidationError):
        _settings(app_env="prod", login_returns_tokens=False, file_store="azure", forwarded_allow_ips="*")
    _settings(app_env="dev", forwarded_allow_ips="*")


@pytest.mark.parametrize("bad", ["172.18.0.0/99", "not-an-ip", "10.0.0.1, nope"])
def test_malformed_forwarded_ips_rejected(bad):
    with pytest.raises(ValidationError):
        _settings(forwarded_allow_ips=bad)


def test_list_and_cidr_forwarded_ips_accepted():
    _settings(
        app_env="prod", login_returns_tokens=False, file_store="azure",
        forwarded_allow_ips="10.0.0.0/8, 127.0.0.1",
    )


def test_cookie_defaults():
    s = _settings()
    assert (s.cookie_auth_path, s.access_cookie_max_age, s.refresh_cookie_max_age) == (
        "/auth", 900, 2_592_000)


def test_cookie_auth_path_accepts_prefixed_path():
    assert _settings(cookie_auth_path="/api/auth").cookie_auth_path == "/api/auth"


@pytest.mark.parametrize("bad", ["auth", "/auth/", "api/auth", ""])
def test_cookie_auth_path_rejects_bad_values(bad):
    with pytest.raises(ValidationError):
        _settings(cookie_auth_path=bad)


def test_llm_defaults():
    s = _settings()
    assert (s.llm_provider, s.llm_model, s.llm_max_output_tokens) == ("openai", "gpt-4.1-mini", 500)


def test_fake_llm_rejected_in_prod_but_allowed_in_dev():
    with pytest.raises(ValidationError):
        _settings(app_env="prod", login_returns_tokens=False, file_store="azure", llm_provider="fake")
    _settings(app_env="dev", llm_provider="fake")


@pytest.mark.parametrize("bad", [0, -1, 2001])
def test_llm_max_output_tokens_is_bounded(bad):
    with pytest.raises(ValidationError):
        _settings(llm_max_output_tokens=bad)


def test_ask_defaults():
    s = _settings()
    assert (s.ask_min_score, s.ask_max_k) == (0.25, 8)


@pytest.mark.parametrize("field,bad", [
    ("ask_min_score", -0.1), ("ask_min_score", 1.1), ("ask_max_k", 0), ("ask_max_k", 21),
])
def test_ask_settings_are_bounded(field, bad):
    with pytest.raises(ValidationError):
        _settings(**{field: bad})


def test_monthly_question_limit_default_and_bound():
    assert _settings().monthly_question_limit == 500
    with pytest.raises(ValidationError):
        _settings(monthly_question_limit=0)


def test_login_tokens_in_body_allowed_in_dev_but_not_prod():
    assert _settings(app_env="dev").login_returns_tokens is True
    _settings(app_env="prod", login_returns_tokens=False, file_store="azure")
    with pytest.raises(ValidationError):
        _settings(app_env="prod", login_returns_tokens=True)


def test_local_file_store_is_allowed_in_dev_but_not_prod():
    assert _settings(app_env="dev").file_store == "local"
    _settings(app_env="prod", login_returns_tokens=False, file_store="azure")
    with pytest.raises(ValidationError):
        _settings(app_env="prod", login_returns_tokens=False, file_store="local")
