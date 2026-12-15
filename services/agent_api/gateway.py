"""Goi cong cu that: MCP qua LiteLLM, va sandbox-runner cho run_python/probe."""

from __future__ import annotations

from typing import Any

import httpx

from services.agent_api.mcp_client import SERVER_OF_TOOL, forward_headers
from services.agent_api.metrics import SANDBOX_RUNS
from services.agent_api.routes import ToolGateway
from shared.contracts.sandbox import Probe, RunResult


class LiteLlmToolGateway(ToolGateway):
    """JWT nguoi dung duoc chuyen tiep nguyen ven; MOI MCP server tu kiem lai."""

    def __init__(self, litellm_base_url: str, sandbox_base_url: str, sandbox_token: str) -> None:
        self._litellm = litellm_base_url.rstrip("/")
        self._sandbox = sandbox_base_url.rstrip("/")
        self._sandbox_token = sandbox_token

    async def call_tool(self, tool: str, args: dict[str, Any], user_token: str) -> Any:
        if tool == "run_python":
            return (await self.run_python(str(args.get("code", "")))).model_dump(mode="json")
        if tool not in SERVER_OF_TOOL:
            raise ValueError(f"Cong cu khong thuoc MCP: {tool}")

        import httpx2
        from mcp import ClientSession
        from mcp.client.streamable_http import streamable_http_client

        client = httpx2.AsyncClient(headers=forward_headers(user_token), timeout=120)
        async with (
            client,
            streamable_http_client(f"{self._litellm}/mcp", http_client=client) as (read, write),
            ClientSession(read, write) as session,
        ):
            await session.initialize()
            ket_qua = await session.call_tool(tool, args)
        if getattr(ket_qua, "is_error", False):
            # Loi cong cu phai noi len de agent bao that, khong tra rong gia vo thanh cong.
            raise RuntimeError(f"Cong cu {tool} bao loi: {ket_qua}")
        return getattr(ket_qua, "structured_content", None) or [
            block.text for block in getattr(ket_qua, "content", []) if hasattr(block, "text")
        ]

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
