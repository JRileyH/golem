"""Passwords, hashed with scrypt (Python's own): slow on purpose, salted, compared in constant time."""

import base64
import hashlib
import hmac
import secrets
import threading
from functools import cache

N, R, P = 2**14, 8, 1  # scrypt's cost: about 50 ms and 16 MB a hash
# Hashes at once: each takes 16 MB, so many sign-ins at once would take the app's memory.
AT_ONCE = threading.BoundedSemaphore(2)


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int, length: int) -> bytes:
    with AT_ONCE:
        return hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, dklen=length)


def hashed(password: str) -> str:
    salt = secrets.token_bytes(16)
    key = _scrypt(password, salt, N, R, P, 32)
    return "$".join(["scrypt", str(N), str(R), str(P), _b64(salt), _b64(key)])


def matches(password: str, stored: str) -> bool:
    try:
        kind, n, r, p, salt, key = stored.split("$")
    except ValueError:
        return False
    if kind != "scrypt":
        return False
    found = _scrypt(password, _unb64(salt), int(n), int(r), int(p), len(_unb64(key)))
    return hmac.compare_digest(found, _unb64(key))


@cache
def _nobodys() -> str:
    return hashed(secrets.token_urlsafe(16))


def waste_time(password: str) -> None:
    """As long as checking a password takes: so an email no one has answers as slowly as one
    someone has, and doesn't say which emails have accounts."""
    matches(password, _nobodys())


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
