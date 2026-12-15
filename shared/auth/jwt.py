"""Phat va kiem JWT. Nguon su that: docs/API-SPEC.md + pseudocode/03-auth-mcp.md.

Quy tac cung:
- Thuat toan CO DINH la HS256. Token khai bao `alg: none` hay thuat toan khac bi tu choi.
- Bat buoc co `exp`, `sub`, `role`, `iss`, `iat`.
- `role` ngoai tap biet truoc -> Forbidden (phan biet voi InvalidToken).
- Khoa lay tu bien moi truong JWT_SECRET, khong co khoa mac dinh.
"""

import os
import time
from typing import Final

import jwt as pyjwt

from shared.contracts.identity import ISSUER, ROLES, Claims, Role

ALGORITHM: Final[str] = "HS256"
REQUIRED_CLAIMS: Final[list[str]] = ["iss", "sub", "role", "iat", "exp"]


class AuthError(Exception):
    """Loi xac thuc chung."""


class InvalidToken(AuthError):
    """Token sai dinh dang, sai chu ky, sai issuer hoac thieu claim."""


class TokenExpired(AuthError):
    """Token con dung dinh dang nhung da het han."""


class Forbidden(AuthError):
    """Token hop le nhung vai tro khong duoc phep."""


def _load_secret() -> str:
    secret = os.environ.get("JWT_SECRET")
    if not secret:
        raise RuntimeError(
            "Thieu bien moi truong JWT_SECRET. Khong co khoa mac dinh: "
            "sinh khoa ngau nhien >= 24 ky tu va dat vao .env."
        )
    return secret


JWT_SECRET: Final[str] = _load_secret()


def issue(sub: str, role: Role, ttl_seconds: int) -> str:
    """Ky mot token HS256 cho `sub` voi `role`, song `ttl_seconds` giay."""
    if ttl_seconds <= 0:
        raise ValueError("ttl_seconds phai > 0")
    issued_at = int(time.time())
    payload = {
        "iss": ISSUER,
        "sub": sub,
        "role": role,
        "iat": issued_at,
        "exp": issued_at + ttl_seconds,
    }
    return pyjwt.encode(payload, JWT_SECRET, algorithm=ALGORITHM)


def verify_token(token: str) -> Claims:
    """Kiem token va tra Claims da validate. Nem InvalidToken/TokenExpired/Forbidden."""
    try:
        payload = pyjwt.decode(
            token,
            JWT_SECRET,
            algorithms=[ALGORITHM],
            issuer=ISSUER,
            options={"require": REQUIRED_CLAIMS},
        )
    except pyjwt.ExpiredSignatureError as exc:
        raise TokenExpired("Token da het han") from exc
    except pyjwt.InvalidTokenError as exc:
        raise InvalidToken(f"Token khong hop le: {exc}") from exc

    role = payload.get("role")
    if role not in ROLES:
        raise Forbidden(f"Vai tro khong duoc phep: {role!r}")

    try:
        return Claims.model_validate(payload)
    except ValueError as exc:
        raise InvalidToken(f"Claims khong dung hop dong: {exc}") from exc


def bearer_token(header_value: str | None) -> str:
    """Tach token tu header Authorization. Thieu hoac sai dinh dang -> InvalidToken."""
    if not header_value:
        raise InvalidToken("Thieu header Authorization")
    scheme, _, token = header_value.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise InvalidToken("Header Authorization phai co dang 'Bearer <token>'")
    return token.strip()
