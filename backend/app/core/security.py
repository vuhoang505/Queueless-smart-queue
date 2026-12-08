from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.core.config import get_settings
from app.core.errors import DomainError

password_hasher = PasswordHasher(time_cost=3, memory_cost=65_536, parallelism=4)


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, encoded: str) -> bool:
    try:
        return password_hasher.verify(encoded, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def password_needs_rehash(encoded: str) -> bool:
    try:
        return password_hasher.check_needs_rehash(encoded)
    except InvalidHashError:
        return True


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def encode_auth_token(
    *, subject: uuid.UUID, token_type: str, expires_delta: timedelta, session_id: uuid.UUID
) -> str:
    now = datetime.now(UTC)
    settings = get_settings()
    payload: dict[str, Any] = {
        "sub": str(subject),
        "sid": str(session_id),
        "typ": token_type,
        "iat": now,
        "nbf": now,
        "exp": now + expires_delta,
        "jti": secrets.token_urlsafe(16),
        "iss": "queueless",
        "aud": "queueless-web",
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_auth_token(token: str, expected_type: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            audience="queueless-web",
            issuer="queueless",
        )
    except jwt.PyJWTError as exc:
        raise DomainError("INVALID_TOKEN", "Phiên đăng nhập không hợp lệ", 401) from exc
    if payload.get("typ") != expected_type:
        raise DomainError("INVALID_TOKEN_TYPE", "Loại token không hợp lệ", 401)
    return payload


def issue_ticket_access_token(ticket_id: uuid.UUID, nonce: bytes) -> str:
    """Create a reproducible, high-entropy capability without storing the plaintext token."""
    secret = get_settings().ticket_token_secret.encode("utf-8")
    signature = hmac.new(secret, ticket_id.bytes + nonce, hashlib.sha256).digest()
    raw = ticket_id.bytes + signature
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def ticket_id_from_access_token(token: str) -> uuid.UUID:
    try:
        padded = token + "=" * (-len(token) % 4)
        raw = base64.urlsafe_b64decode(padded.encode("ascii"))
        if len(raw) != 48:
            raise ValueError
        return uuid.UUID(bytes=raw[:16])
    except (ValueError, UnicodeError) as exc:
        raise DomainError("INVALID_TICKET_TOKEN", "Mã truy cập vé không hợp lệ", 401) from exc


def verify_ticket_access_token(token: str, ticket_id: uuid.UUID, nonce: bytes, stored_hash: str) -> bool:
    expected = issue_ticket_access_token(ticket_id, nonce)
    return hmac.compare_digest(hash_token(token), stored_hash) and hmac.compare_digest(token, expected)


def issue_public_ws_ticket(branch_id: uuid.UUID) -> str:
    now = datetime.now(UTC)
    settings = get_settings()
    return jwt.encode(
        {
            "typ": "ws_public",
            "branch_id": str(branch_id),
            "iat": now,
            "nbf": now,
            "exp": now + timedelta(seconds=60),
            "jti": secrets.token_urlsafe(16),
            "iss": "queueless",
            "aud": "queueless-ws",
        },
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )


def decode_public_ws_ticket(token: str, branch_id: uuid.UUID) -> None:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            audience="queueless-ws",
            issuer="queueless",
        )
    except jwt.PyJWTError as exc:
        raise DomainError("INVALID_WS_TICKET", "Vé kết nối thời gian thực không hợp lệ", 401) from exc
    if payload.get("typ") != "ws_public" or payload.get("branch_id") != str(branch_id):
        raise DomainError("INVALID_WS_TICKET", "Vé kết nối không thuộc chi nhánh", 401)

