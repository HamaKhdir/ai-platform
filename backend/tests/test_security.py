from argon2 import PasswordHasher

from app.core.security import hash_password, needs_rehash, verify_password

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
