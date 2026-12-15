"""Goi cong cu that: MCP truc tiep tren tung server, va sandbox-runner cho run_python/probe."""

from __future__ import annotations

from typing import Any

import httpx

from services.agent_api.mcp_client import (
    SERVER_OF_TOOL,
    base_url_of_tool,
    forward_headers,
    mcp_base_url,
)
from services.agent_api.metrics import SANDBOX_RUNS
from services.agent_api.routes import ToolGateway
from shared.contracts.sandbox import Probe, RunResult


def _texts(message: dict[str, Any] | None) -> str:
    """Gop text trong cac `parts` cua mot message A2A."""
    if not message:
        return ""
    return " ".join(phan.get("text", "") for phan in message.get("parts", []) or []).strip()


class LiteLlmToolGateway(ToolGateway):
    """JWT nguoi dung di thang toi MCP server; MOI server tu kiem lai (hai lop)."""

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

    async def call_tool(self, tool: str, args: dict[str, Any], user_token: str) -> Any:
        if tool == "run_python":
            return (await self.run_python(str(args.get("code", "")))).model_dump(mode="json")
        if tool == "ask_research_agent":
            return await self.ask_research_agent(str(args.get("question", "")))
        if tool not in SERVER_OF_TOOL:
            raise ValueError(f"Cong cu khong thuoc MCP: {tool}")

        from mcp import ClientSession
        from mcp.client.streamable_http import streamablehttp_client

        async with (
            streamablehttp_client(
                base_url_of_tool(tool), headers=forward_headers(user_token), timeout=120
            ) as (read, write, _),
            ClientSession(read, write) as session,
        ):
            await session.initialize()
            ket_qua = await session.call_tool(tool, args)
        if getattr(ket_qua, "isError", False):
            # Loi cong cu phai noi len de agent bao that, khong tra rong gia vo thanh cong.
            raise RuntimeError(f"Cong cu {tool} bao loi: {ket_qua}")
        return getattr(ket_qua, "structuredContent", None) or [
            block.text for block in getattr(ket_qua, "content", []) if hasattr(block, "text")
        ]

    async def list_tools(self, user_token: str) -> list[dict[str, Any]]:
        """Gop danh sach cong cu cua ca ba MCP server. Server nao loi thi nem len."""
        from mcp import ClientSession
        from mcp.client.streamable_http import streamablehttp_client

        gop: list[dict[str, Any]] = []
        for server in sorted(set(SERVER_OF_TOOL.values())):
            async with (
                streamablehttp_client(
                    mcp_base_url(server), headers=forward_headers(user_token), timeout=120
                ) as (read, write, _),
                ClientSession(read, write) as session,
            ):
                await session.initialize()
                ket_qua = await session.list_tools()
            for cong_cu in ket_qua.tools:
                gop.append(
                    {
                        "name": cong_cu.name,
                        "description": cong_cu.description or "",
                        "input_schema": cong_cu.inputSchema,
                    }
                )
        return gop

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
