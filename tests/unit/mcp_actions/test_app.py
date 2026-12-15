"""Spec 03: server MCP dang ky dung mot cong cu, docstring la hop dong voi mo hinh."""

import asyncio
import pathlib

from services.mcp_actions.app import build_server
from services.mcp_actions.repository import CreditRequestRepository


def test_dang_ky_dung_mot_cong_cu_ghi(repository: CreditRequestRepository) -> None:
    server = build_server(repository)
    tools = asyncio.run(server.list_tools())

    assert [tool.name for tool in tools] == ["create_credit_request"]


def test_docstring_neu_du_quyen_tac_dung_ghi_va_idempotent(
    repository: CreditRequestRepository,
) -> None:
    server = build_server(repository)
    tool = asyncio.run(server.list_tools())[0]
    mo_ta = (tool.description or "").lower()

    assert "analyst" in mo_ta and "viewer" in mo_ta
    assert "idempotent" in mo_ta
    assert "erp.credit_requests" in mo_ta
    assert "nghien cuu" in mo_ta


def test_tham_so_dung_ten_trong_hop_dong(repository: CreditRequestRepository) -> None:
    server = build_server(repository)
    tool = asyncio.run(server.list_tools())[0]
    thuoc_tinh = tool.input_schema["properties"]

    assert {"account_id", "requested_vnd", "reason", "idempotency_key"} <= set(thuoc_tinh)
    assert "role" not in thuoc_tinh and "sub" not in thuoc_tinh


def test_dockerfile_chay_bang_user_khong_phai_root() -> None:
    dockerfile = pathlib.Path("services/mcp_actions/Dockerfile").read_text(encoding="utf-8")
    assert "USER 10014" in dockerfile
    assert "python:3.11-slim" in dockerfile
