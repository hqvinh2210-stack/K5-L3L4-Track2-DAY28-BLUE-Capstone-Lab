"""Diem vao that cua agent-api: noi runner LangGraph va gateway MCP vao routes."""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from services.agent_api.routes import ToolGateway, create_app


def build_gateway() -> ToolGateway:
    from services.agent_api.gateway import LiteLlmToolGateway

    return LiteLlmToolGateway(
        litellm_base_url=os.environ.get("LITELLM_BASE_URL", "http://litellm:4000"),
        sandbox_base_url=os.environ.get("SANDBOX_BASE_URL", "http://sandbox-runner:8000"),
        sandbox_token=os.environ.get("SANDBOX_TOKEN", ""),
        a2a_base_url=os.environ.get("A2A_BASE_URL", "http://research-agent:8000"),
        a2a_token=os.environ.get("A2A_TOKEN", ""),
    )


def build_runner(gateway: ToolGateway | None = None) -> Any:
    """Runner that (LangGraph + checkpoint Postgres + cong cu loc theo vai tro).

    Duoc tao o day de routes khong phu thuoc LangGraph: test tang HTTP dung runner gia.
    Cong cu dung LAI MOI LUOT vi danh sach phu thuoc vai tro cua nguoi goi.

    Checkpointer duoc gan o su kien startup (xem `create_default_app`).
    """
    from services.agent_api.langgraph_runner import LangGraphAgentRunner
    from services.agent_api.tools_factory import build_tools

    cong = gateway if gateway is not None else build_gateway()

    def tools_factory(claims: Any, thread_key: str) -> list[Any]:
        return build_tools(cong, claims, thread_key)

    return LangGraphAgentRunner(tools_factory=tools_factory)


def create_default_app() -> Any:
    from services.agent_api.memory import build_checkpointer, setup_checkpoint_tables
    from services.agent_api.tracing import flush

    gateway = build_gateway()
    runner = build_runner(gateway)
    app = create_app(runner, gateway)

    # FastAPI 0.168 bo `add_event_handler`: boc lifespan san co thay vi them handler.
    lifespan_goc = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(scope_app: Any) -> AsyncIterator[None]:
        await asyncio.to_thread(setup_checkpoint_tables)
        saver, pool = build_checkpointer()
        async with pool, lifespan_goc(scope_app):
            await pool.wait()
            runner.set_checkpointer(saver)
            try:
                yield
            finally:
                await asyncio.to_thread(flush)

    app.router.lifespan_context = lifespan
    return app


app = create_default_app() if os.environ.get("AGENT_API_EAGER") == "1" else None
