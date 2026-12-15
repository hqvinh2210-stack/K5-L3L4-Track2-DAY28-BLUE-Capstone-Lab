"""mcp-actions: MCP streamable HTTP tai /mcp, them /health va /metrics."""

from __future__ import annotations

import os
from typing import Annotated, Any

import psycopg
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import Field
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse, Response

from services.mcp_actions.metrics import REGISTRY
from services.mcp_actions.repository import AccountNotFound, CreditRequestRepository
from services.mcp_actions.tools import ToolDenied, ToolInvalidArgument
from services.mcp_actions.tools import create_credit_request as run_tool

SERVER_NAME = "mcp-actions"


def _dsn() -> str:
    dsn = os.environ.get("ACTIONS_DB_DSN")
    if not dsn:
        raise RuntimeError("Thieu ACTIONS_DB_DSN (role agent_app, chi INSERT erp.credit_requests)")
    return dsn


def build_repository() -> CreditRequestRepository:
    dsn = _dsn()
    return CreditRequestRepository(lambda: psycopg.connect(dsn))


def build_server(repository: CreditRequestRepository) -> MCPServer[Any]:
    server: MCPServer[Any] = MCPServer(name=SERVER_NAME, version="1.0.0")

    @server.tool(name="create_credit_request")
    def create_credit_request(
        ctx: Context[Any, Any],
        account_id: Annotated[str, Field(description="Ma khach hang dang C-<so>, vi du C-1042")],
        requested_vnd: Annotated[
            int, Field(description="So tien de nghi nang len, VND, 0 < x <= 5.000.000.000")
        ],
        reason: Annotated[str, Field(description="Ly do nghiep vu, khong duoc de trong")],
        idempotency_key: Annotated[
            str, Field(description="Khoa chong ghi trung, 8-80 ky tu, on dinh theo y dinh")
        ],
    ) -> dict[str, object]:
        """Tao yeu cau nang han muc tin dung trong ERP.

        KHI NAO DUNG: chi khi nguoi dung neu RO ma khach, so tien va ly do, VA buoc
        duyet cua con nguoi da dong y. Cau hoi nghien cuu hay tra cuu KHONG dung cong cu nay.

        QUYEN: analyst hoac admin. viewer va research bi tu choi.

        TAC DUNG GHI: them mot dong trang thai `submitted` vao erp.credit_requests.
        Cong cu idempotent: goi lai voi cung idempotency_key tra ve CUNG request_id va
        KHONG tao them dong. Gui lai cung yeu cau thi cu goi lai cong cu nay.

        TRA VE: request_id (R-<so>), status, created, idempotent_replay.

        LOI: tham so sai hop dong, tai khoan khong ton tai, thieu quyen.
        """
        result = run_tool(
            repository,
            ctx.headers,
            account_id=account_id,
            requested_vnd=requested_vnd,
            reason=reason,
            idempotency_key=idempotency_key,
        )
        return result.model_dump(mode="json")

    # custom_route cua SDK chua co type hint -> bo qua canh bao untyped-decorator.
    @server.custom_route("/health", methods=["GET"])  # type: ignore[untyped-decorator]
    async def health(_: Request) -> Response:
        return JSONResponse({"status": "ok"})

    @server.custom_route("/metrics", methods=["GET"])  # type: ignore[untyped-decorator]
    async def metrics(_: Request) -> Response:
        return PlainTextResponse(generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)

    return server


def create_app() -> Any:
    server = build_server(build_repository())
    return server.streamable_http_app(
        streamable_http_path="/mcp",
        json_response=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )


__all__ = [
    "AccountNotFound",
    "ToolDenied",
    "ToolInvalidArgument",
    "build_repository",
    "build_server",
    "create_app",
]
