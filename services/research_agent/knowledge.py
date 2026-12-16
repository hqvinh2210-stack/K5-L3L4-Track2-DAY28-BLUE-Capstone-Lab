"""Tim tai lieu qua mcp-knowledge bang token vai tro `research` tu phat.

Token do CHINH service nay phat (ttl ngan), khong nhan tu nguoi goi: nguoi goi
khong the dung research-agent de leo thang quyen doc tai lieu.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Final, Protocol

from shared.auth.jwt import issue

RESEARCH_TOKEN_TTL_SECONDS: Final[int] = 120
DEFAULT_TOP_K: Final[int] = 4


@dataclass(frozen=True, slots=True)
class FoundDocument:
    doc_id: str
    title: str
    content: str
    score: float


class DocumentSearch(Protocol):
    async def search(self, question: str, top_k: int) -> list[FoundDocument]: ...


def research_token() -> str:
    """Token vai tro research, song 120 giay."""
    return issue(sub="research-agent", role="research", ttl_seconds=RESEARCH_TOKEN_TTL_SECONDS)


def parse_documents(payload: Any) -> list[FoundDocument]:
    """Doc ket qua search_documents cua A. Thieu truong -> bo qua ban ghi do."""
    if isinstance(payload, str):
        payload = json.loads(payload)
    rows = (
        payload.get("documents", payload.get("result", []))
        if isinstance(payload, dict)
        else payload
    )
    found: list[FoundDocument] = []
    if not isinstance(rows, list):
        return found
    for row in rows:
        if not isinstance(row, dict):
            continue
        doc_id = row.get("doc_id") or row.get("id")
        if not doc_id:
            continue
        found.append(
            FoundDocument(
                doc_id=str(doc_id),
                title=str(row.get("title", "")),
                content=str(row.get("content", "")),
                score=float(row.get("score", 0.0)),
            )
        )
    return found


class McpKnowledgeSearch:
    """Goi cong cu search_documents qua MCP streamable HTTP."""

    def __init__(self, base_url: str | None = None) -> None:
        self._base_url = base_url or os.environ.get(
            "MCP_KNOWLEDGE_URL", "http://mcp-knowledge:8000/mcp"
        )

    async def search(self, question: str, top_k: int = DEFAULT_TOP_K) -> list[FoundDocument]:
        from mcp import ClientSession
        from mcp.client.streamable_http import streamablehttp_client
        from mcp.types import TextContent

        # Token research do chinh service nay phat, ttl 120 giay.
        headers = {"Authorization": f"Bearer {research_token()}"}
        async with (
            streamablehttp_client(self._base_url, headers=headers, timeout=60) as (
                read,
                write,
                _,
            ),
            ClientSession(read, write) as session,
        ):
            await session.initialize()
            ket_qua = await session.call_tool(
                "search_documents", {"query": question, "top_k": top_k}
            )
        if ket_qua.isError:
            raise RuntimeError("MCP Knowledge không trả được tài liệu")
        if ket_qua.structuredContent is not None:
            return parse_documents(ket_qua.structuredContent)
        documents = []
        for block in ket_qua.content:
            if isinstance(block, TextContent):
                documents.extend(parse_documents(block.text))
        return documents
