import os
from contextvars import ContextVar
from hmac import compare_digest
from typing import cast

import jwt
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

from shared.role_a.knowledge import Role

ROLE: ContextVar[Role] = ContextVar("caller_role")
CALLS = Counter("day28_mcp_tool_calls_total", "Read tool calls", ["tool", "outcome"])
DENIED = Counter("day28_mcp_tool_denied_total", "Read tool refusals", ["tool", "role"])
GENERAL: set[Role] = {"viewer", "analyst", "admin"}
ALL: set[Role] = GENERAL | {"research"}


def authorize_tool(name: str, permitted: set[Role]) -> Role:
    role = ROLE.get()
    if role not in permitted:
        DENIED.labels(name, role).inc()
        CALLS.labels(name, "denied").inc()
        raise ToolError("Forbidden: tool is unavailable for your role")
    return role


def complete(name: str) -> None:
    CALLS.labels(name, "ok").inc()


class Authentication:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] != "/mcp":
            await self.app(scope, receive, send)
            return
        authorization = Request(scope).headers.get("authorization", "")
        scheme, _, bearer = authorization.partition(" ")
        try:
            if scheme.lower() != "bearer" or not bearer:
                raise jwt.InvalidTokenError()
            claims = jwt.decode(
                bearer,
                os.environ["JWT_SECRET"],
                algorithms=["HS256"],
                issuer="vin-day28",
                options={"require": ["exp", "sub", "role"]},
            )
            if not isinstance(claims["sub"], str) or not claims["sub"].strip():
                raise jwt.InvalidTokenError()
            role = claims["role"]
            if not isinstance(role, str) or role not in ALL:
                raise jwt.InvalidTokenError()
        except jwt.InvalidTokenError:
            await JSONResponse(
                {"detail": "Invalid bearer token"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )(scope, receive, send)
            return
        token = ROLE.set(cast(Role, role))
        try:
            await self.app(scope, receive, send)
        finally:
            ROLE.reset(token)


def server(name: str) -> FastMCP:
    mcp = FastMCP(
        name,
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=[
                "mcp-data:*",
                "mcp-knowledge:*",
                "mcp-data",
                "mcp-knowledge",
                "127.0.0.1:*",
                "localhost:*",
                "testserver",
            ],
            allowed_origins=["http://127.0.0.1:*", "http://localhost:*"],
        ),
    )

    @mcp.custom_route("/health", methods=["GET"])
    async def health(_: Request) -> Response:
        return JSONResponse({"status": "ok"})

    @mcp.custom_route("/metrics", methods=["GET"])
    async def metrics(request: Request) -> Response:
        credential = f"Bearer {os.environ['PIPELINE_TOKEN']}"
        if not compare_digest(
            request.headers.get("authorization", "").encode(), credential.encode()
        ):
            return JSONResponse({"detail": "Invalid metrics credentials"}, status_code=401)
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return mcp
