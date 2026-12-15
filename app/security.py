"""Passwords, login sessions, one-click links, and the encryption of stored keys."""

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from cryptography.fernet import Fernet, InvalidToken

from .config import settings

SESSION_DAYS = 30


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def check_password(password: str, stored: str) -> bool:
    try:
        kind, salt, digest = stored.split("$")
        if kind != "scrypt":
            return False
        again = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(again, base64.b64decode(digest))
    except (ValueError, TypeError):
        return False


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_id(token: str) -> str:
    """What the database keeps: a hash, so a stolen database holds no working logins."""
    return hashlib.sha256((token or "").encode()).hexdigest()


def session_expiry() -> datetime:
    return datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS)


def aware(dt: datetime | None) -> datetime | None:
    """SQLite gives back times without a zone; they were stored as UTC."""
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _fernet() -> Fernet:
    key = settings().secret_key
    if not key:
        raise RuntimeError("SECRET_KEY is empty in .env")
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(key.encode()).digest()))


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode() if value else ""


def decrypt(value: str) -> str:
    if not value:
        return ""
    try:
        return _fernet().decrypt(value.encode()).decode()
    except (InvalidToken, ValueError):
        return ""


def sign(text: str) -> str:
    """A short signature for a public link (a receipt, an email picture): nobody can guess the next one."""
    return hmac.new(settings().secret_key.encode(), text.encode(), hashlib.sha256).hexdigest()[:20]


def signed(kind: str, row_id: int) -> str:
    return f"{row_id}-{sign(f'{kind}:{row_id}')}"


def unsign(kind: str, ref: str) -> int | None:
    head, _, sig = (ref or "").partition("-")
    if not head.isdigit() or not hmac.compare_digest(sig, sign(f"{kind}:{head}")):
        return None
    return int(head)
