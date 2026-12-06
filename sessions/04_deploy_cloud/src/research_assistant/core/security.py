"""Passwords and access tokens (FastAPI tutorial "OAuth2 with Password, Bearer with JWT tokens").

Flow:  POST /auth/signup -> the password is stored only as an Argon2 hash
       POST /auth/token  -> username + password checked -> a signed JWT {"sub": user_id, "exp": ...}
       every /v1 route   -> Authorization: Bearer <JWT> -> signature and expiry verified -> user_id
"""
from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash

from research_assistant.core.config import Settings

ALGORITHM = "HS256"
password_hash = PasswordHash.recommended()  # Argon2: slow and salted on purpose
DUMMY_HASH = password_hash.hash("dummy password")  # checked for unknown users: same response time, names not revealed


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, stored_hash: str | None) -> bool:
    if stored_hash is None:
        password_hash.verify(password, DUMMY_HASH)
        return False
    return password_hash.verify(password, stored_hash)


def create_access_token(user_id: str, settings: Settings) -> tuple[str, int]:
    expires = timedelta(minutes=settings.access_token_minutes)
    claims = {"sub": user_id, "exp": datetime.now(timezone.utc) + expires}
    return jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm=ALGORITHM), int(expires.total_seconds())


def decode_access_token(token: str, settings: Settings) -> str | None:
    """The user_id, or None if the signature or the expiry is wrong."""
    try:
        return jwt.decode(token, settings.jwt_secret.get_secret_value(), algorithms=[ALGORITHM])["sub"]
    except (jwt.InvalidTokenError, KeyError):
        return None
