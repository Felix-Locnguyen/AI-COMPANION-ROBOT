"""Mã hóa API key — Fernet (authenticated symmetric encryption).
Key lấy từ ENCRYPTION_KEY trong .env; chỉ giải mã trong bộ nhớ khi gọi provider."""
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


class KeyCryptoError(Exception):
    """Không mã hóa/giải mã được key (ENCRYPTION_KEY sai hoặc dữ liệu hỏng)."""


def _fernet() -> Fernet:
    try:
        return Fernet(get_settings().encryption_key.encode())
    except Exception as e:
        raise KeyCryptoError(f"ENCRYPTION_KEY không hợp lệ: {e}") from e


def encrypt(value: str) -> bytes:
    try:
        return _fernet().encrypt(value.encode())
    except KeyCryptoError:
        raise
    except Exception as e:
        raise KeyCryptoError(f"Mã hóa key thất bại: {e}") from e


def decrypt(token: bytes) -> str:
    try:
        return _fernet().decrypt(token).decode()
    except KeyCryptoError:
        raise
    except InvalidToken as e:
        raise KeyCryptoError(
            "Giải mã key thất bại — ENCRYPTION_KEY sai hoặc dữ liệu hỏng"
        ) from e
    except Exception as e:
        raise KeyCryptoError(f"Giải mã key thất bại: {e}") from e
