"""Lay va goi cong cu MCP TRUC TIEP tren tung MCP server.

- Danh sach cong cu duoc cache THEO VAI TRO, TTL ~5 phut.
- Moi request gan JWT NGUOI DUNG o `Authorization` va traceparent.
- Loi cua MCP duoc nem len de agent bao that, khong tra ket qua rong gia vo thanh cong.

Vi sao KHONG di qua /mcp cua LiteLLM: LiteLLM 1.111 khong gui bat ky credential nao
cua client o chang `initialize`, nen mcp-data/mcp-knowledge (phan quyen o lop 1 bang
JWT trong `Authorization`) luon tra 401 va danh sach cong cu rong. Dua JWT nguoi dung
di thang giu nguyen HAI LOP phan quyen va ma tran quyen. LiteLLM van la gateway cho
alias `llm`/`embed` (ngan sach, chi phi, Langfuse).
"""

from __future__ import annotations

import os
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Final, Protocol

from shared.contracts.identity import Role

TOOL_CACHE_TTL_SECONDS: Final[float] = 300.0

SERVER_OF_TOOL: Final[dict[str, str]] = {
    "describe_dataset": "data",
    "read_crm": "data",
    "read_erp": "data",
    "query_gold": "data",
    "get_lineage": "data",
    "search_documents": "knowledge",
    "get_document": "knowledge",
    "create_credit_request": "actions",
}


def mcp_base_url(server: str) -> str:
    """URL /mcp cua mot MCP server. Doi duoc bang env de test/chay cuc bo."""
    bien = f"MCP_{server.upper()}_URL"
    return os.environ.get(bien, f"http://mcp-{server}:8000/mcp").rstrip("/")


def base_url_of_tool(tool: str) -> str:
    """URL MCP server so huu `tool`. Tool la -> ValueError."""
    server = SERVER_OF_TOOL.get(tool)
    if server is None:
        raise ValueError(f"Cong cu khong thuoc MCP: {tool}")
    return mcp_base_url(server)


def forward_headers(user_token: str, traceparent: str | None = None) -> dict[str, str]:
    """JWT nguoi dung o `Authorization` (lop 1 cua MCP server doc o day) va cung
    gui kem `x-mcp-<server>-authorization` cho lop 2 cua mcp-actions."""
    headers = {
        f"x-mcp-{server}-authorization": f"Bearer {user_token}"
        for server in sorted(set(SERVER_OF_TOOL.values()))
    }
    headers["Authorization"] = f"Bearer {user_token}"
    headers["traceparent"] = traceparent or new_traceparent()
    return headers


def new_traceparent() -> str:
    """W3C traceparent de noi trace agent-api voi trace cua LiteLLM (diem cong)."""
    return f"00-{uuid.uuid4().hex}-{uuid.uuid4().hex[:16]}-01"


def short_name(tool_name: str) -> str:
    """`mcp_data-read_crm` hoac `data/read_crm` -> `read_crm`."""
    for sep in ("/", "-"):
        if sep in tool_name:
            phan = tool_name.rsplit(sep, 1)[-1]
            if phan in SERVER_OF_TOOL:
                return phan
    return tool_name


class McpTransport(Protocol):
    """Lop goi MCP that. Tach ra de test khong can mang."""

    async def list_tools(self, user_token: str) -> list[dict[str, Any]]: ...
    async def call_tool(
        self, tool: str, args: dict[str, Any], user_token: str
    ) -> dict[str, Any]: ...


@dataclass
class _CacheEntry:
    expires_at: float
    tools: list[dict[str, Any]]


@dataclass
class ToolCatalog:
    """Cache danh sach cong cu theo vai tro, TTL 5 phut."""

    transport: McpTransport
    ttl_seconds: float = TOOL_CACHE_TTL_SECONDS
    _cache: dict[Role, _CacheEntry] = field(default_factory=dict)
    _now: Any = time.monotonic

    async def list_tools(self, role: Role, user_token: str) -> list[dict[str, Any]]:
        entry = self._cache.get(role)
        now = self._now()
        if entry is not None and entry.expires_at > now:
            return entry.tools
        tools = await self.transport.list_tools(user_token)
        self._cache[role] = _CacheEntry(expires_at=now + self.ttl_seconds, tools=tools)
        return tools

    def invalidate(self) -> None:
        self._cache.clear()
