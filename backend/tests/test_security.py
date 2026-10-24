import uuid
from datetime import timedelta

import jwt as pyjwt
import pytest
from argon2 import PasswordHasher

from app.core.config import get_settings
from app.core.security import (
    TokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    needs_rehash,
    verify_password,
)

PW = "not-a-real-password"


def test_hash_is_argon2id_and_not_the_password():
    h = hash_password(PW)
    assert h.startswith("$argon2id$")
    assert PW not in h


def test_correct_password_verifies():
    assert verify_password(hash_password(PW), PW) is True


def test_wrong_password_is_rejected():
    assert verify_password(hash_password(PW), "wrong-password") is False


def test_same_password_gives_different_hashes():
    assert hash_password(PW) != hash_password(PW)


def test_invalid_hash_returns_false_instead_of_raising():
    assert verify_password("not-a-hash", PW) is False
    assert verify_password("", PW) is False


def test_fresh_hash_does_not_need_rehash():
    assert needs_rehash(hash_password(PW)) is False


def test_invalid_hash_needs_rehash():
    assert needs_rehash("not-a-hash") is True


def test_hash_with_weaker_parameters_needs_rehash():
    weak = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash(PW)
    assert weak.startswith("$argon2id$")
    assert needs_rehash(weak) is True
    # پاسوۆردەکە هێشتا بە hash ی لاواز دەپشکنرێت (پێش گۆڕینی)
    assert verify_password(weak, PW) is True


# ---- JWT ----
UID = uuid.uuid4()
TID = uuid.uuid4()


def _secret() -> str:
    return get_settings().jwt_secret.get_secret_value()


def test_token_roundtrip_returns_user_and_tenant():
    token = create_access_token(UID, TID)
    assert decode_access_token(token) == (UID, TID)


def test_expired_token_is_rejected():
    token = create_access_token(UID, TID, expires_in=timedelta(seconds=-10))
    with pytest.raises(TokenError):
        decode_access_token(token)


def test_tampered_token_is_rejected():
    token = create_access_token(UID, TID)
    head, payload, sig = token.split(".")
    bad = f"{head}.{payload}.{'A' * len(sig)}"
    with pytest.raises(TokenError):
        decode_access_token(bad)


def test_token_signed_with_other_secret_is_rejected():
    forged = pyjwt.encode(
        {"sub": str(UID), "tid": str(TID), "iat": 1, "exp": 9999999999, "jti": "x"},
        "some-other-secret-that-is-long-enough-0000000000",
        algorithm="HS256",
    )
    with pytest.raises(TokenError):
        decode_access_token(forged)


def test_alg_none_token_is_rejected():
    unsigned = pyjwt.encode(
        {"sub": str(UID), "tid": str(TID), "iat": 1, "exp": 9999999999, "jti": "x"},
        key=None,
        algorithm="none",
    )
    with pytest.raises(TokenError):
        decode_access_token(unsigned)


@pytest.mark.parametrize("missing", ["sub", "tid", "exp", "iat", "jti"])
def test_token_missing_a_claim_is_rejected(missing):
    claims = {
        "sub": str(UID), "tid": str(TID),
        "iat": 1, "exp": 9999999999, "jti": "x",
    }
    del claims[missing]
    token = pyjwt.encode(claims, _secret(), algorithm="HS256")
    with pytest.raises(TokenError):
        decode_access_token(token)


def test_non_uuid_subject_is_rejected():
    token = pyjwt.encode(
        {"sub": "not-a-uuid", "tid": str(TID), "iat": 1, "exp": 9999999999, "jti": "x"},
        _secret(),
        algorithm="HS256",
    )
    with pytest.raises(TokenError):
        decode_access_token(token)


def test_garbage_is_rejected():
    with pytest.raises(TokenError):
        decode_access_token("not-a-token")


def test_decode_claims_returns_jti_and_exp():
    import time

    from app.core.security import decode_claims

    c = decode_claims(create_access_token(UID, TID))
    assert (c.user_id, c.tenant_id) == (UID, TID)
    assert c.jti
    assert c.exp > time.time()


def test_decode_claims_gives_unique_jti_per_token():
    from app.core.security import decode_claims

    a = decode_claims(create_access_token(UID, TID))
    b = decode_claims(create_access_token(UID, TID))
    assert a.jti != b.jti


def test_decode_claims_rejects_garbage():
    from app.core.security import decode_claims

    with pytest.raises(TokenError):
        decode_claims("not-a-token")


def test_wrong_algorithm_token_is_rejected():
    import time

    import jwt

    from app.core.security import decode_claims

    now = int(time.time())
    payload = {"sub": str(UID), "tid": str(TID), "jti": "x", "iat": now, "exp": now + 600}
    from app.core.config import get_settings

    secret = get_settings().jwt_secret.get_secret_value()
    token = jwt.encode(payload, secret, algorithm="HS512")
    with pytest.raises(TokenError):
        decode_claims(token)
