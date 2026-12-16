"""Runner that: LangChain create_agent + checkpoint Postgres + interrupt duyet nguoi."""

from __future__ import annotations

import os
from typing import Any

from services.agent_api.agent import build_agent, denied_tool_names
from services.agent_api.mcp_client import short_name
from services.agent_api.runner import AgentRunner, AgentTurn, NoPendingApproval
from services.agent_api.tracing import run_config
from shared.contracts.chat import Interrupt, ThreadInfo
from shared.contracts.identity import Claims

NHAC_TONG_HOP = "Hay tong hop ket qua cong cu o tren thanh cau tra loi tieng Viet cho nguoi dung."


def extract_tool_calls(messages: list[Any]) -> list[str]:
    """Ten NGAN cua cong cu da goi, giu thu tu, bo trung lien tiep."""
    ten: list[str] = []
    for message in messages:
        for call in getattr(message, "tool_calls", []) or []:
            goi = short_name(str(call.get("name", "")))
            if goi and (not ten or ten[-1] != goi):
                ten.append(goi)
    return ten


def extract_answer(messages: list[Any]) -> str:
    for message in reversed(messages):
        if getattr(message, "type", "") == "ai" and not getattr(message, "tool_calls", None):
            noi_dung = getattr(message, "content", "")
            if isinstance(noi_dung, list):
                noi_dung = "\n".join(
                    block if isinstance(block, str) else block.get("text", "")
                    for block in noi_dung
                    if isinstance(block, str)
                    or (isinstance(block, dict) and block.get("type") == "text")
                )
            if isinstance(noi_dung, str) and noi_dung.strip():
                return noi_dung.strip()
    return ""


def extract_interrupt(state: dict[str, Any]) -> Interrupt | None:
    ngat = state.get("__interrupt__") or []
    for item in ngat:
        gia_tri = getattr(item, "value", item)
        if isinstance(gia_tri, dict) and gia_tri.get("action"):
            return Interrupt.model_validate(gia_tri)
    return None


def current_turn_messages(state: dict[str, Any]) -> list[Any]:
    messages = list(state.get("messages", []))
    for index in range(len(messages) - 1, -1, -1):
        message = messages[index]
        if getattr(message, "type", "") == "human" and message.content != NHAC_TONG_HOP:
            return messages[index:]
    return messages


class LangGraphAgentRunner(AgentRunner):
    """Mot agent moi cho moi luot (cong cu phu thuoc vai tro), checkpoint dung chung."""

    def __init__(self, checkpointer: Any | None = None, tools_factory: Any | None = None) -> None:
        self._checkpointer = checkpointer
        self._tools_factory = tools_factory

    def set_checkpointer(self, checkpointer: Any) -> None:
        """Gan checkpointer sau khi dung: ban async chi dung duoc trong event loop."""
        self._checkpointer = checkpointer

    def _graph(self, claims: Claims, thread_key: str) -> Any:
        tools = self._tools_factory(claims, thread_key) if self._tools_factory else []
        return build_agent(tools=tools, checkpointer=self._checkpointer)

    async def invoke(self, claims: Claims, thread_key: str, message: str) -> AgentTurn:
        graph = self._graph(claims, thread_key)
        config = run_config(claims, thread_key, "chat")
        snapshot = await graph.aget_state(config) if self._checkpointer is not None else None
        if snapshot is not None and snapshot.interrupts:
            state = {**snapshot.values, "__interrupt__": snapshot.interrupts}
        else:
            state = await graph.ainvoke({"messages": [("user", message)]}, config=config)
        return await self._to_turn(claims, graph, config, state)

    async def resume(self, claims: Claims, thread_key: str, approve: bool) -> AgentTurn:
        from langgraph.types import Command

        graph = self._graph(claims, thread_key)
        config = run_config(claims, thread_key, "resume")
        if self._checkpointer is None or not (await graph.aget_state(config)).interrupts:
            raise NoPendingApproval(thread_key)
        state = await graph.ainvoke(
            Command(resume={"approved": approve, "by": claims.sub}), config=config
        )
        return await self._to_turn(claims, graph, config, state)

    async def _to_turn(
        self, claims: Claims, graph: Any, config: dict[str, Any], state: dict[str, Any]
    ) -> AgentTurn:
        ngat = extract_interrupt(state)
        messages = current_turn_messages(state)
        answer = "" if ngat is not None else extract_answer(messages)
        if ngat is None and not answer:
            # Mo hinh dung het token cho suy luan an -> nhac tong hop DUNG MOT LAN.
            state = await graph.ainvoke({"messages": [("user", NHAC_TONG_HOP)]}, config=config)
            ngat = extract_interrupt(state)
            messages = current_turn_messages(state)
            answer = extract_answer(messages)
        denied = denied_tool_names(claims.role)
        return AgentTurn(
            answer=answer,
            tool_calls=[tool for tool in extract_tool_calls(messages) if tool not in denied],
            denied_tools=denied,
            interrupt=ngat,
        )

    async def thread_info(self, thread_key: str) -> ThreadInfo | None:
        if self._checkpointer is None:
            return None
        config = {"configurable": {"thread_id": thread_key}}
        # Checkpointer la ban async (xem memory.build_checkpointer): phai dung aget_tuple.
        diem = await self._checkpointer.aget_tuple(config)
        if diem is None:
            return None
        messages = diem.checkpoint.get("channel_values", {}).get("messages", [])
        return ThreadInfo(
            thread_id=thread_key.split(":", 1)[-1],
            messages=len(messages),
            checkpoint_id=str(diem.config["configurable"].get("checkpoint_id", "")),
            last=[str(getattr(m, "content", ""))[:200] for m in messages[-3:]],
        )


def build_default_runner() -> LangGraphAgentRunner:  # pragma: no cover - can DB that
    from services.agent_api.memory import build_checkpointer

    if os.environ.get("AGENT_DB_DSN"):
        saver, _pool = build_checkpointer()  # chi dung duoc khi da o trong event loop
        return LangGraphAgentRunner(checkpointer=saver)
    return LangGraphAgentRunner()
