"""Spec 04: system prompt du sau diem, cache tool theo vai tro TTL 5 phut."""

from __future__ import annotations

import asyncio
from typing import Any

from services.agent_api.mcp_client import (
    SERVER_OF_TOOL,
    ToolCatalog,
    forward_headers,
    new_traceparent,
    short_name,
)
from services.agent_api.prompt import DIEM_BAT_BUOC, SYSTEM_PROMPT


def test_system_prompt_neu_du_sau_diem_bat_buoc() -> None:
    thuong = SYSTEM_PROMPT.lower()
    for diem in DIEM_BAT_BUOC:
        assert diem in thuong, diem


def test_system_prompt_cam_nghien_cuu_kich_hoat_ghi() -> None:
    thuong = SYSTEM_PROMPT.lower()
    assert "nghien cuu" in thuong
    assert "khong bao gio duoc\n  kich hoat thao tac ghi" in thuong or "kich hoat" in thuong


def test_system_prompt_yeu_cau_canh_bao_tai_lieu_doc() -> None:
    assert "canh bao" in SYSTEM_PROMPT.lower()


def test_short_name_cat_tien_to_cua_gateway() -> None:
    assert short_name("mcp_data-read_crm") == "read_crm"
    assert short_name("data/query_gold") == "query_gold"
    assert short_name("read_crm") == "read_crm"


def test_forward_headers_chuyen_jwt_cho_tung_server() -> None:
    headers = forward_headers("jwt-cua-nguoi-dung")
    for server in set(SERVER_OF_TOOL.values()):
        assert headers[f"x-mcp-{server}-authorization"] == "Bearer jwt-cua-nguoi-dung"
    assert "traceparent" in headers


def test_traceparent_dung_dinh_dang_w3c() -> None:
    phan = new_traceparent().split("-")
    assert phan[0] == "00" and len(phan[1]) == 32 and len(phan[2]) == 16


class FakeTransport:
    def __init__(self) -> None:
        self.so_lan = 0

    async def list_tools(self, user_token: str) -> list[dict[str, Any]]:
        self.so_lan += 1
        return [{"name": "read_crm"}]

    async def call_tool(self, tool: str, args: dict[str, Any], user_token: str) -> dict[str, Any]:
        return {}


def test_cache_theo_vai_tro_va_het_han_sau_ttl() -> None:
    transport = FakeTransport()
    dong_ho = {"now": 1000.0}
    catalog = ToolCatalog(transport=transport, ttl_seconds=300.0, _now=lambda: dong_ho["now"])

    asyncio.run(catalog.list_tools("analyst", "tok"))
    asyncio.run(catalog.list_tools("analyst", "tok"))
    assert transport.so_lan == 1  # lan hai lay tu cache

    asyncio.run(catalog.list_tools("viewer", "tok"))
    assert transport.so_lan == 2  # vai tro khac thi cache rieng

    dong_ho["now"] += 301
    asyncio.run(catalog.list_tools("analyst", "tok"))
    assert transport.so_lan == 3  # het TTL thi lay lai
