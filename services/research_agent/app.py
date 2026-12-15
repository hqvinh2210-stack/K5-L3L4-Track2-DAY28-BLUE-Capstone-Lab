"""research-agent: A2A JSON-RPC tai `/`, agent card cong khai, /health, /metrics."""

from __future__ import annotations

import os
import secrets
from collections.abc import Awaitable, Callable

from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes.agent_card_routes import create_agent_card_routes
from a2a.server.routes.fastapi_routes import add_a2a_routes_to_fastapi
from a2a.server.routes.jsonrpc_routes import create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore
from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from starlette.requests import Request
from starlette.responses import JSONResponse

from services.research_agent.card import build_agent_card
from services.research_agent.executor import PolicyResearchExecutor
from services.research_agent.knowledge import DocumentSearch, McpKnowledgeSearch
from services.research_agent.metrics import REGISTRY
from services.research_agent.summarize import LiteLlmSummarizer, Summarizer

CARD_URL = "/.well-known/agent-card.json"
MO_CONG_KHAI = (CARD_URL, "/health", "/metrics")


def _a2a_token() -> str:
    token = os.environ.get("A2A_TOKEN")
    if not token:
        raise RuntimeError("Thieu A2A_TOKEN")
    return token


async def require_bearer(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Card, health, metrics mo. Moi POST con lai phai co bearer A2A_TOKEN."""
    if request.url.path in MO_CONG_KHAI or request.method in {"GET", "HEAD", "OPTIONS"}:
        return await call_next(request)

    header = request.headers.get("authorization", "")
    prefix = "bearer "
    if not header.lower().startswith(prefix) or not secrets.compare_digest(
        header[len(prefix) :].strip(), _a2a_token()
    ):
        return JSONResponse({"detail": "Thieu hoac sai bearer A2A_TOKEN"}, status_code=401)
    return await call_next(request)


def create_app(
    search: DocumentSearch | None = None, summarizer: Summarizer | None = None
) -> FastAPI:
    card = build_agent_card()
    executor = PolicyResearchExecutor(
        search or McpKnowledgeSearch(), summarizer or LiteLlmSummarizer()
    )
    handler = DefaultRequestHandler(
        agent_executor=executor, task_store=InMemoryTaskStore(), agent_card=card
    )

    app = FastAPI(title="research-agent", version="1.0.0")
    app.middleware("http")(require_bearer)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/metrics")
    def metrics() -> Response:
        return Response(generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)

    add_a2a_routes_to_fastapi(
        app,
        agent_card_routes=create_agent_card_routes(card, card_url=CARD_URL),
        jsonrpc_routes=create_jsonrpc_routes(handler, rpc_url="/"),
    )
    return app
