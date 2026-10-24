import hmac
import secrets

from fastapi import Response

from app.core.config import get_settings

ACCESS = "access_token"
REFRESH = "refresh_token"
CSRF = "csrf_token"


def _common() -> dict:
    s = get_settings()
    return {"secure": s.app_env == "prod", "samesite": "strict"}


def set_auth_cookies(response: Response, access: str, refresh: str) -> None:
    s = get_settings()
    response.set_cookie(ACCESS, access, max_age=s.access_cookie_max_age,
                        path="/", httponly=True, **_common())
    response.set_cookie(REFRESH, refresh, max_age=s.refresh_cookie_max_age,
                        path=s.cookie_auth_path, httponly=True, **_common())
    response.set_cookie(CSRF, secrets.token_urlsafe(32), max_age=s.access_cookie_max_age,
                        path="/", httponly=False, **_common())


def clear_auth_cookies(response: Response) -> None:
    s = get_settings()
    for name, path in ((ACCESS, "/"), (REFRESH, s.cookie_auth_path), (CSRF, "/")):
        response.delete_cookie(name, path=path, **_common())


def csrf_ok(cookie_value: str | None, header_value: str | None) -> bool:
    if not cookie_value or not header_value:
        return False
    return hmac.compare_digest(cookie_value.encode(), header_value.encode())
