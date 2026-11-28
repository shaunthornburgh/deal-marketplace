import hashlib
import secrets
from datetime import datetime, timedelta, timezone

LOGIN_TOKEN_TTL = timedelta(minutes=15)
INVITE_TTL = timedelta(days=7)
SESSION_TTL = timedelta(days=30)
SESSION_COOKIE = "session"


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def now() -> datetime:
    return datetime.now(timezone.utc)

REF_COOKIE = "ref_partner"
REF_COOKIE_TTL = timedelta(days=30)
