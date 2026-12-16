"""Run the real graph and tools against a scripted model and in-memory checkpoint."""

import asyncio
from typing import Any

import pytest
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver

from services.agent_api import agent
from services.agent_api.app import build_runner
from services.agent_api.routes import ToolGateway
from services.agent_api.runner import NoPendingApproval
from shared.auth.jwt import verify_token
from shared.contracts.identity import Claims


class ScriptedChat(FakeMessagesListChatModel):
    def bind_tools(self, *args: Any, **kwargs: Any) -> "ScriptedChat":
        return self


class RecordingGateway(ToolGateway):
    def __init__(self) -> None:
        self.writes: list[dict[str, Any]] = []

    async def call_tool(self, tool: str, args: dict[str, Any], user_token: str) -> dict[str, str]:
        assert tool == "create_credit_request"
        assert verify_token(user_token).sub == "analyst"
        self.writes.append(args)
        return {"request_id": "R-1", "status": "submitted"}


def test_graph_executes_write_only_for_a_pending_approval(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JWT_SECRET", "fixture-secret-for-signing-claims-only")
    model = ScriptedChat(
        responses=[
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "call_1",
                        "name": "create_credit_request",
                        "args": {
                            "account_id": "C-42",
                            "requested_vnd": 9_000_000,
                            "reason": "Mua thiết bị",
                        },
                    }
                ],
            ),
            AIMessage(content="Đã gửi yêu cầu R-1."),
        ]
    )
    monkeypatch.setattr(agent, "build_model", lambda: model)
    gateway = RecordingGateway()
    runner = build_runner(gateway)
    runner.set_checkpointer(InMemorySaver())
    claims = Claims(sub="analyst", role="analyst", iat=0, exp=1, iss="vin-day28")

    async def exercise() -> None:
        key = "analyst:thread"
        pause = await runner.invoke(claims, key, "Tăng hạn mức C-42.")
        assert pause.interrupt is not None and pause.interrupt.requested_vnd == 9_000_000
        retry = await runner.invoke(claims, key, "Tôi xác nhận trong tin nhắn này.")
        assert retry.interrupt == pause.interrupt
        with pytest.raises(NoPendingApproval):
            await runner.resume(claims, "analyst:other-thread", True)
        assert gateway.writes == []

        done = await runner.resume(claims, key, True)
        assert done.answer == "Đã gửi yêu cầu R-1."
        assert len(gateway.writes) == 1
        assert len(gateway.writes[0]["idempotency_key"]) == 64
        with pytest.raises(NoPendingApproval):
            await runner.resume(claims, key, True)

    asyncio.run(exercise())
