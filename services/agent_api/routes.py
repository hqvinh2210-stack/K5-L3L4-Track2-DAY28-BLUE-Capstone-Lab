"""agent-api: dung du 8 duong dan trong docs/API-SPEC.md."""

from __future__ import annotations

import time
import uuid
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, ConfigDict, Field

from services.agent_api.auth import current_claims, login, raw_token
from services.agent_api.memory import is_owner, thread_key
from services.agent_api.metrics import AGENT_CHAT_SECONDS, AGENT_CHATS, REGISTRY, TOOL_DENIED
from services.agent_api.runner import AgentRunner, AgentTurn, NoPendingApproval
from shared.auth.permissions import is_allowed, is_known_tool
from shared.contracts.chat import ChatRequest, ChatResponse, ResumeRequest, ThreadInfo
from shared.contracts.identity import Claims
from shared.contracts.sandbox import Probe


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1)
    password: str = Field(min_length=1)


class LoginResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    access_token: str
    token_type: str = "bearer"
    role: str


class ToolCallRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool: str = Field(min_length=1)
    args: dict[str, Any] = Field(default_factory=dict)


class ToolCallResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool: str
    result: Any


class ToolGateway:
    """Goi thang MCP (cho /tools/call) va sandbox probe. Tach ra de test thay the."""

    async def call_tool(self, tool: str, args: dict[str, Any], user_token: str) -> Any:
        raise NotImplementedError

    async def sandbox_probe(self) -> Probe:
        raise NotImplementedError


def to_response(thread_id: str, turn: AgentTurn) -> ChatResponse:
    return ChatResponse(
        thread_id=thread_id,
        status="approval_required" if turn.interrupt is not None else "done",
        answer=turn.answer,
        tool_calls=list(turn.tool_calls),
        denied_tools=list(turn.denied_tools),
        interrupt=turn.interrupt,
    )


def create_app(runner: AgentRunner, gateway: ToolGateway) -> FastAPI:
    app = FastAPI(title="agent-api", version="1.0.0")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/metrics")
    def metrics() -> Response:
        return Response(generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)

    @app.post("/auth/login")
    def auth_login(body: LoginRequest) -> LoginResponse:
        token, role = login(body.username, body.password)
        return LoginResponse(access_token=token, role=role)

    @app.post("/chat")
    async def chat(
        body: ChatRequest, claims: Annotated[Claims, Depends(current_claims)]
    ) -> ChatResponse:
        thread_id = body.thread_id or uuid.uuid4().hex[:12]
        key = thread_key(claims.sub, thread_id)
        bat_dau = time.monotonic()
        try:
            turn = await runner.invoke(claims, key, body.message)
        except Exception:
            AGENT_CHATS.labels(outcome="error").inc()
            raise
        finally:
            AGENT_CHAT_SECONDS.observe(time.monotonic() - bat_dau)
        AGENT_CHATS.labels(outcome=turn.status).inc()
        return to_response(thread_id, turn)

    @app.post("/chat/resume")
    async def chat_resume(
        body: ResumeRequest, claims: Annotated[Claims, Depends(current_claims)]
    ) -> ChatResponse:
        # Nguoi duyet phai la analyst/admin. viewer khong bao gio duyet duoc.
        if claims.role not in {"analyst", "admin"}:
            TOOL_DENIED.labels(tool="chat_resume", role=claims.role).inc()
            raise HTTPException(status_code=403, detail="Chi analyst hoac admin duoc duyet")
        key = thread_key(claims.sub, body.thread_id)
        try:
            turn = await runner.resume(claims, key, body.approve)
        except NoPendingApproval as exc:
            raise HTTPException(409, "Không có đề nghị đang chờ duyệt") from exc
        AGENT_CHATS.labels(outcome=turn.status).inc()
        return to_response(body.thread_id, turn)

    @app.get("/threads/{thread_id}")
    async def thread_detail(
        thread_id: str, claims: Annotated[Claims, Depends(current_claims)]
    ) -> ThreadInfo:
        key = thread_key(claims.sub, thread_id)
        if not is_owner(key, claims.sub):  # pragma: no cover - bat buoc theo dinh nghia
            raise HTTPException(status_code=404, detail="Khong tim thay thread")
        info = await runner.thread_info(key)
        if info is None:
            # 404 chu khong phai 403: khong tiet lo thread cua nguoi khac co ton tai hay khong.
            raise HTTPException(status_code=404, detail="Khong tim thay thread")
        return info

    @app.post("/tools/call")
    async def tools_call(
        body: ToolCallRequest,
        claims: Annotated[Claims, Depends(current_claims)],
        token: Annotated[str, Depends(raw_token)],
    ) -> ToolCallResponse:
        if not is_known_tool(body.tool) and body.tool not in {"run_python", "ask_research_agent"}:
            raise HTTPException(status_code=404, detail=f"Khong co cong cu {body.tool}")
        if body.tool == "create_credit_request":
            TOOL_DENIED.labels(tool=body.tool, role=claims.role).inc()
            raise HTTPException(403, "Tạo yêu cầu qua /chat và /chat/resume")
        if not is_allowed(body.tool, claims.role):
            TOOL_DENIED.labels(tool=body.tool, role=claims.role).inc()
            raise HTTPException(status_code=403, detail=f"Vai tro {claims.role} bi tu choi")
        ket_qua = await gateway.call_tool(body.tool, body.args, token)
        return ToolCallResponse(tool=body.tool, result=ket_qua)

    @app.get("/sandbox/probe")
    async def sandbox_probe(_: Annotated[Claims, Depends(current_claims)]) -> Probe:
        return await gateway.sandbox_probe()

    return app
