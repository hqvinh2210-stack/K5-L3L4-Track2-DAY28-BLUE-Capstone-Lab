"""Cong cu MCP duy nhat duoc GHI du lieu.

Hai lop phan quyen (docs/ARCHITECTURE.md): backend da chan truoc, server nay van
kiem lai JWT tu header cua chinh request MCP. Khong bao gio doc role/sub tu tham so
cong cu, vi tham so do mo hinh sinh ra.
"""

from __future__ import annotations

from collections.abc import Mapping

from pydantic import ValidationError

from services.mcp_actions.metrics import TOOL_CALLS, TOOL_DENIED
from services.mcp_actions.repository import AccountNotFound, CreditRequestRepository
from shared.auth.jwt import AuthError, bearer_token, verify_token
from shared.auth.permissions import is_allowed
from shared.contracts.credit import CreditCommand, CreditResult
from shared.contracts.identity import Claims

TOOL_NAME = "create_credit_request"

# LiteLLM chuyen tiep JWT nguoi dung bang x-mcp-<server>-authorization; mot so duong
# goi (agent-api goi thang khi debug) dung Authorization. Chap nhan ca hai, uu tien
# header chuyen tiep cua gateway.
HEADER_NAMES = ("x-mcp-actions-authorization", "authorization")


class ToolDenied(Exception):
    """Tu choi vi thieu quyen hoac token khong hop le."""


class ToolInvalidArgument(Exception):
    """Tham so sai hop dong. Thong diep phai neu ro truong nao sai."""


def claims_from_headers(headers: Mapping[str, str] | None) -> Claims:
    """Lay danh tinh tu header cua request MCP. Thieu/sai -> ToolDenied."""
    if not headers:
        raise ToolDenied("Thieu header xac thuc")
    lowered = {name.lower(): value for name, value in headers.items()}
    for name in HEADER_NAMES:
        if lowered.get(name):
            try:
                return verify_token(bearer_token(lowered[name]))
            except AuthError as exc:
                raise ToolDenied(f"Token khong dung: {exc}") from exc
    raise ToolDenied("Thieu header xac thuc")


def authorize(headers: Mapping[str, str] | None) -> Claims:
    """Verify token roi kiem quyen cong cu. Tu choi thi dem metric theo vai tro."""
    claims = claims_from_headers(headers)
    if not is_allowed(TOOL_NAME, claims.role):
        TOOL_DENIED.labels(tool=TOOL_NAME, role=claims.role).inc()
        TOOL_CALLS.labels(tool=TOOL_NAME, outcome="denied").inc()
        raise ToolDenied(f"Vai tro {claims.role} khong duoc goi {TOOL_NAME}")
    return claims


def validate_command(
    account_id: str, requested_vnd: int, reason: str, idempotency_key: str
) -> CreditCommand:
    """Kiem tham so TRUOC khi cham DB. Loi phai noi ro truong nao sai."""
    try:
        return CreditCommand(
            account_id=account_id,
            requested_vnd=requested_vnd,
            reason=reason,
            idempotency_key=idempotency_key,
        )
    except ValidationError as exc:
        chi_tiet = "; ".join(
            f"{'.'.join(str(p) for p in loi['loc'])}: {loi['msg']}" for loi in exc.errors()
        )
        raise ToolInvalidArgument(f"THAM SO KHONG HOP LE: {chi_tiet}") from exc


def create_credit_request(
    repository: CreditRequestRepository,
    headers: Mapping[str, str] | None,
    account_id: str,
    requested_vnd: int,
    reason: str,
    idempotency_key: str,
) -> CreditResult:
    """Thuc thi cong cu. Tach khoi SDK de unit test khong can dung MCP transport."""
    authorize(headers)
    command = validate_command(account_id, requested_vnd, reason, idempotency_key)
    try:
        stored = repository.create_credit_request(
            command.account_id,
            command.requested_vnd,
            command.reason,
            command.idempotency_key,
        )
    except AccountNotFound:
        TOOL_CALLS.labels(tool=TOOL_NAME, outcome="error").inc()
        raise
    TOOL_CALLS.labels(tool=TOOL_NAME, outcome="ok").inc()
    return CreditResult(
        request_id=stored.request_id,
        status=stored.status,
        created=stored.created,
        idempotent_replay=not stored.created,
    )
