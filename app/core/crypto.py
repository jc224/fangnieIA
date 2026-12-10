"""Encryption of the OAuth tokens stored in the database."""

from cryptography.fernet import Fernet

from app.config import get_settings
from app.core.errors import ConnectorUnavailable


def _fernet() -> Fernet:
    key = get_settings().token_enc_key
    if not key:
        raise ConnectorUnavailable
    return Fernet(key.encode())


def encrypt(value: str) -> bytes:
    return _fernet().encrypt(value.encode())


def decrypt(value: bytes) -> str:
    return _fernet().decrypt(value).decode()
