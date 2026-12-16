"""Versioned password hashes using Python's PBKDF2 implementation."""
from hashlib import pbkdf2_hmac
from hmac import compare_digest
from secrets import token_bytes

ITERATIONS = 600_000
ALGORITHM = "pbkdf2_sha256"
PASSWORD_MIN = 10
PASSWORD_MAX = 128
DUMMY_HASH = f"{ALGORITHM}${ITERATIONS}${'00' * 16}${'00' * 32}"


def _derive(password: str, salt: bytes, iterations: int) -> bytes:
    return pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)


def hash_password(password: str) -> str:
    salt = token_bytes(16)
    return f"{ALGORITHM}${ITERATIONS}${salt.hex()}${_derive(password, salt, ITERATIONS).hex()}"


def verify_password(password: str, encoded: str) -> bool:
    algorithm, iterations, salt, expected = encoded.split("$")
    return algorithm == ALGORITHM and compare_digest(
        _derive(password, bytes.fromhex(salt), int(iterations)), bytes.fromhex(expected)
    )
