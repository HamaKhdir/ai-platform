from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

# پارامێتەرەکان بە گریمانەی argon2-cffi ماون. بۆ production دەبێت بەپێی
# سەرچاوەی سێرڤەر و ڕێنمایی OWASP ڕێک بخرێن.
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    """True تەنها ئەگەر پاسوۆرد ڕاست بێت. هەرگیز هەڵە ڕاناگەیەنێت."""
    try:
        return _hasher.verify(stored_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(stored_hash: str) -> bool:
    """True ئەگەر hash ەکە بە پارامێتەری کۆن دروست کرابێت."""
    try:
        return _hasher.check_needs_rehash(stored_hash)
    except InvalidHashError:
        return True
