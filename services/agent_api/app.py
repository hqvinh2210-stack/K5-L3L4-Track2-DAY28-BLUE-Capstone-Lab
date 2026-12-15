"""Diem vao that cua agent-api: noi runner LangGraph va gateway MCP vao routes."""

from __future__ import annotations

import os
from typing import Any

from services.agent_api.routes import ToolGateway, create_app
from services.agent_api.runner import AgentRunner


def build_runner() -> AgentRunner:
    """Runner that (LangGraph + checkpoint Postgres).

    Duoc tao o day de routes khong phu thuoc LangGraph: test tang HTTP dung runner gia.
    """
    from services.agent_api.langgraph_runner import LangGraphAgentRunner

    return LangGraphAgentRunner()


def build_gateway() -> ToolGateway:
    from services.agent_api.gateway import LiteLlmToolGateway

    return LiteLlmToolGateway(
        litellm_base_url=os.environ.get("LITELLM_BASE_URL", "http://litellm:4000"),
        sandbox_base_url=os.environ.get("SANDBOX_BASE_URL", "http://sandbox-runner:8000"),
        sandbox_token=os.environ.get("SANDBOX_TOKEN", ""),
    )


def create_default_app() -> Any:
    return create_app(build_runner(), build_gateway())


app = create_default_app() if os.environ.get("AGENT_API_EAGER") == "1" else None
