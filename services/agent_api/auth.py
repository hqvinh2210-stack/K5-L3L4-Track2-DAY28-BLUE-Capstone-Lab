"""Dang nhap va lay danh tinh tu Bearer token cho agent-api."""

from __future__ import annotations

import os
import secrets
from typing import Annotated, Final

from fastapi import Header, HTTPException

from shared.auth.jwt import AuthError, bearer_token, issue, verify_token
from shared.contracts.identity import Claims, Role

TOKEN_TTL_SECONDS: Final[int] = 3600

USER_ROLES: Final[dict[str, Role]] = {"analyst": "analyst", "viewer": "viewer"}
PASSWORD_ENV: Final[dict[str, str]] = {
    "analyst": "ANALYST_PASSWORD",
    "viewer": "VIEWER_PASSWORD",
}


def login(username: str, password: str) -> tuple[str, Role]:
    """Tra (access_token, role). Sai thong tin -> 401, khong noi sai o dau."""
    role = USER_ROLES.get(username)
    mong_doi = os.environ.get(PASSWORD_ENV.get(username, ""), "")
    hop_le = bool(role) and bool(mong_doi) and secrets.compare_digest(password, mong_doi)
    if not hop_le or role is None:
        raise HTTPException(status_code=401, detail="Sai tai khoan hoac mat khau")
    return issue(sub=username, role=role, ttl_seconds=TOKEN_TTL_SECONDS), role


def current_claims(authorization: Annotated[str | None, Header()] = None) -> Claims:
    """Danh tinh cua nguoi goi. Token thieu/sai/het han -> 401."""
    try:
        return verify_token(bearer_token(authorization))
    except AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


def raw_token(authorization: Annotated[str | None, Header()] = None) -> str:
    """Token nguyen van de chuyen tiep sang MCP (moi server tu kiem lai)."""
    try:
        return bearer_token(authorization)
    except AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
