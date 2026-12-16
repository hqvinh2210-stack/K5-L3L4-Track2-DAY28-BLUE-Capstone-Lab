"""Serve MCP through LiteLLM, A2A research, and sandbox operations."""

from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx

from services.agent_api.mcp_client import SERVER_OF_TOOL, forward_headers
from services.agent_api.metrics import SANDBOX_RUNS
from services.agent_api.routes import ToolGateway
from shared.contracts.sandbox import Probe, RunResult


def _texts(message: dict[str, Any] | None) -> str:
    """Gop text trong cac `parts` cua mot message A2A."""
    if not message:
        return ""
    return " ".join(phan.get("text", "") for phan in message.get("parts", []) or []).strip()


class LiteLlmToolGateway(ToolGateway):
    """Authenticate to LiteLLM separately from the JWT each MCP server verifies."""

    def __init__(
        self,
        litellm_base_url: str,
        sandbox_base_url: str,
        sandbox_token: str,
        a2a_base_url: str = "http://research-agent:8000",
        a2a_token: str = "",
    ) -> None:
        self._litellm = litellm_base_url.rstrip("/")
        self._sandbox = sandbox_base_url.rstrip("/")
        self._sandbox_token = sandbox_token
        self._a2a = a2a_base_url.rstrip("/")
        self._a2a_token = a2a_token

    @asynccontextmanager
    async def _mcp_session(self, user_token: str) -> AsyncIterator[Any]:
        from mcp import ClientSession
        from mcp.client.streamable_http import streamablehttp_client

        key = os.environ["LITELLM_KEY_AGENT_API"]
        headers = forward_headers(user_token) | {"x-litellm-api-key": f"Bearer {key}"}
        async with (
            streamablehttp_client(f"{self._litellm}/mcp/", headers=headers, timeout=120) as (
                read,
                write,
                _,
            ),
            ClientSession(read, write) as session,
        ):
            await session.initialize()
            yield session

    async def call_tool(self, tool: str, args: dict[str, Any], user_token: str) -> Any:
        if tool == "run_python":
            return (await self.run_python(str(args.get("code", "")))).model_dump(mode="json")
        if tool == "ask_research_agent":
            return await self.ask_research_agent(str(args.get("question", "")))
        if tool not in SERVER_OF_TOOL:
            raise ValueError(f"Cong cu khong thuoc MCP: {tool}")

        async with self._mcp_session(user_token) as session:
            ket_qua = await session.call_tool(f"{SERVER_OF_TOOL[tool]}-{tool}", args)
        if getattr(ket_qua, "isError", False):
            # Loi cong cu phai noi len de agent bao that, khong tra rong gia vo thanh cong.
            raise RuntimeError(f"Cong cu {tool} bao loi: {ket_qua}")
        structured = ket_qua.structuredContent
        if structured is not None:
            return structured.get("result", structured)
        texts = [block.text for block in ket_qua.content if block.type == "text"]
        if len(texts) == 1:
            try:
                return json.loads(texts[0])
            except ValueError:
                return texts[0]
        return texts

    async def list_tools(self, user_token: str) -> list[dict[str, Any]]:
        async with self._mcp_session(user_token) as session:
            result = await session.list_tools()
        return [
            {
                "name": tool.name,
                "description": tool.description or "",
                "input_schema": tool.inputSchema,
            }
            for tool in result.tools
        ]

    async def ask_research_agent(self, question: str) -> dict[str, Any]:
        """A2A JSON-RPC `SendMessage` toi research-agent (a2a-sdk 1.x).

        Ten method theo kieu gRPC va BAT BUOC header `A2A-Version: 1.0`; thieu header
        thi server coi la giao thuc 0.3 va tra -32009.
        """
        import uuid as _uuid

        body = {
            "jsonrpc": "2.0",
            "id": str(_uuid.uuid4()),
            "method": "SendMessage",
            "params": {
                "message": {
                    "role": "ROLE_USER",
                    "parts": [{"text": question}],
                    "messageId": str(_uuid.uuid4()),
                }
            },
        }
        async with httpx.AsyncClient(timeout=240) as client:
            phan_hoi = await client.post(
                f"{self._a2a}/",
                headers={
                    "Authorization": f"Bearer {self._a2a_token}",
                    "A2A-Version": "1.0",
                },
                json=body,
            )
        phan_hoi.raise_for_status()
        goi = phan_hoi.json()
        if "error" in goi:
            raise RuntimeError(f"research-agent bao loi: {goi['error']}")
        task = goi.get("result", {}).get("task", {})
        trang_thai = task.get("status", {})
        if trang_thai.get("state") == "TASK_STATE_FAILED":
            raise RuntimeError(f"research-agent that bai: {_texts(trang_thai.get('message'))}")

        theo_ten: dict[str, list[str]] = {}
        for artifact in task.get("artifacts", []) or []:
            theo_ten.setdefault(artifact.get("name", ""), []).extend(
                phan.get("text", "") for phan in artifact.get("parts", []) or []
            )
        answer = " ".join(theo_ten.get("answer", [])).strip()
        sources = [ma for ma in theo_ten.get("sources", []) if ma]
        if not answer:
            answer = _texts(trang_thai.get("message"))
        return {"answer": answer, "sources": sources}

    async def run_python(self, code: str) -> RunResult:
        async with httpx.AsyncClient(timeout=60) as client:
            phan_hoi = await client.post(
                f"{self._sandbox}/run",
                headers={"Authorization": f"Bearer {self._sandbox_token}"},
                json={"code": code},
            )
        phan_hoi.raise_for_status()
        ket_qua = RunResult.model_validate(phan_hoi.json())
        outcome = "timeout" if ket_qua.timed_out else ("ok" if ket_qua.exit_code == 0 else "error")
        SANDBOX_RUNS.labels(outcome=outcome).inc()
        return ket_qua

    async def sandbox_probe(self) -> Probe:
        async with httpx.AsyncClient(timeout=30) as client:
            phan_hoi = await client.get(
                f"{self._sandbox}/probe",
                headers={"Authorization": f"Bearer {self._sandbox_token}"},
            )
        phan_hoi.raise_for_status()
        return Probe.model_validate(phan_hoi.json())
