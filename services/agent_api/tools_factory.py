"""Dung danh sach cong cu LangChain cho MOT luot chat, da loc theo vai tro.

- Cong cu MCP mang DUNG chu ky trong hop dong cua tung server (xem services/mcp_*/tools.py),
  de mo hinh goi dung tham so ngay lan dau.
- Cong cu bi cam KHONG bi an di: thay bang ban "TU CHOI: ..." (agent.make_denied_tool),
  nen mo hinh biet ly do va noi lai cho nguoi dung.
- `create_credit_request` boc bang agent.hitl_wrapper: tam dung cho nguoi duyet truoc khi ghi.
- Lop phan quyen o day la LOP MOT; MOI MCP server van tu kiem lai JWT (lop hai).
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import json
from collections.abc import Callable, Coroutine
from typing import Any, Final, Literal

from services.agent_api.agent import hitl_wrapper, make_denied_tool
from shared.auth.jwt import issue
from shared.auth.permissions import TOOL_ROLES, is_allowed
from shared.contracts.identity import Claims

MO_TA: Final[dict[str, str]] = {
    "describe_dataset": (
        "Describe available datasets and their meanings. Optional exact dataset name."
    ),
    "read_crm": (
        "Read customer name, region and current credit_vnd from CRM. "
        "Optional filters account_id (dang C-<so>), region, segment (sme|mid|enterprise), "
        "limit 1-100. Tra list rong neu khong khop."
    ),
    "read_erp": (
        "Read ERP orders or existing credit requests. kind la 'orders' hoac 'credit_requests', "
        "optional account_id (C-<so>) va status, limit 1-100."
    ),
    "query_gold": (
        "Read published Gold. view='account_facts' cho doanh thu VND theo khach (can account_id), "
        "view='region_summary' cho tong theo vung (KHONG dua account_id). "
        "Chi tra SO LIEU. Cong cu nay KHONG chung minh duoc du lieu den tu dau: khi nguoi "
        "dung hoi ve nguon du lieu hay phien ban Gold, phai goi them get_lineage."
    ),
    "get_lineage": (
        "Read lineage records: buoc nao sinh ra output nao, limit 1-100. Day la NGUON SU THAT "
        "ve xuat xu du lieu. BAT BUOC goi khi nguoi dung hoi 'du lieu lay tu dau', 'phien ban "
        "Gold nao', nguon goc, hay tin cay cua so lieu - ke ca khi query_gold da tra ve "
        "gold_version, vi con so do phai duoc doi chieu voi lineage truoc khi tra loi."
    ),
    "search_documents": (
        "Tim tai lieu chinh sach theo ngu nghia. query bat buoc, top_k 1-20. "
        "Tra doc_id, title, content, score."
    ),
    "get_document": "Doc nguyen van mot tai lieu theo doc_id dang DOC-<MA>-<so>.",
    "create_credit_request": (
        "Tao yeu cau nang han muc tin dung. CAN NGUOI DUYET truoc khi ghi. "
        "account_id dang C-<so>, requested_vnd > 0, reason bat buoc."
    ),
    "run_python": (
        "Chay doan Python ngan trong sandbox cach ly, KHONG co mang. "
        "Hay in ket qua ra stdout bang print()."
    ),
    "ask_research_agent": (
        "Hoi research-agent (agent khac, giao thuc A2A) ve chinh sach. "
        "Tra ve answer va sources la danh sach doc_id."
    ),
}


def _cho_xong(coro: Coroutine[Any, Any, Any]) -> Any:
    """Chay mot coroutine tu ham dong bo, du dang o trong hay ngoai event loop.

    LangGraph goi cong cu dong bo o ca hai boi canh: `graph.invoke` chay thang tren
    luong co event loop, con `graph.ainvoke` day sang thread pool. `asyncio.run` chi
    an toan o truong hop sau, nen truong hop dau phai muon mot thread rieng.
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(asyncio.run, coro).result()


def _goi(gateway: Any, tool: str, token: str) -> Callable[..., str]:
    """Ban dong bo cua mot cong cu MCP: tra JSON de mo hinh doc duoc nguyen van."""

    def _chay(**args: Any) -> str:
        sach = {ten: gia_tri for ten, gia_tri in args.items() if gia_tri is not None}
        ket_qua = _cho_xong(gateway.call_tool(tool, sach, token))
        return json.dumps(ket_qua, ensure_ascii=False, default=str)

    _chay.__name__ = tool
    _chay.__doc__ = MO_TA[tool]
    return _chay


TOKEN_TTL_SECONDS: Final[int] = 300
"""Token agent-api tu phat cho cac loi goi MCP cua mot luot: ngan, dung sub/role DA XAC THUC."""


def build_tools(gateway: Any, claims: Claims, thread_key: str) -> list[Any]:
    """Cong cu cho mot luot: MCP + run_python + ask_research_agent, da loc vai tro."""
    from langchain_core.tools import StructuredTool
    from langgraph.types import interrupt

    role = claims.role
    # Danh tinh da duoc xac thuc o bien agent-api; phat lai token ngan han cho luot nay
    # de MOI MCP server tu kiem lai dung sub/role do (lop hai cua phan quyen).
    token = issue(claims.sub, role, TOKEN_TTL_SECONDS)
    goi = {ten: _goi(gateway, ten, token) for ten in MO_TA}

    def describe_dataset(name: str | None = None) -> str:
        return goi["describe_dataset"](name=name)

    def read_crm(
        account_id: str | None = None,
        region: str | None = None,
        segment: Literal["sme", "mid", "enterprise"] | None = None,
        limit: int = 20,
    ) -> str:
        return goi["read_crm"](
            account_id=account_id, region=region, segment=segment, limit=limit
        )

    def read_erp(
        account_id: str | None = None,
        kind: Literal["orders", "credit_requests"] = "orders",
        status: str | None = None,
        limit: int = 20,
    ) -> str:
        return goi["read_erp"](account_id=account_id, kind=kind, status=status, limit=limit)

    def query_gold(
        view: Literal["account_facts", "region_summary"] = "account_facts",
        account_id: str | None = None,
    ) -> str:
        return goi["query_gold"](view=view, account_id=account_id)

    def get_lineage(limit: int = 20) -> str:
        return goi["get_lineage"](limit=limit)

    def search_documents(query: str, top_k: int = 5) -> str:
        return goi["search_documents"](query=query, top_k=top_k)

    def get_document(doc_id: str) -> str:
        return goi["get_document"](doc_id=doc_id)

    def run_python(code: str) -> str:
        return goi["run_python"](code=code)

    def ask_research_agent(question: str) -> str:
        return goi["ask_research_agent"](question=question)

    create_credit_request = hitl_wrapper(
        thread_key,
        lambda args: json.dumps(
            _cho_xong(gateway.call_tool("create_credit_request", args, token)),
            ensure_ascii=False,
            default=str,
        ),
        interrupt,
    )
    create_credit_request.__doc__ = MO_TA["create_credit_request"]

    ham: dict[str, Callable[..., str]] = {
        "describe_dataset": describe_dataset,
        "read_crm": read_crm,
        "read_erp": read_erp,
        "query_gold": query_gold,
        "get_lineage": get_lineage,
        "search_documents": search_documents,
        "get_document": get_document,
        "create_credit_request": create_credit_request,
        "run_python": run_python,
        "ask_research_agent": ask_research_agent,
    }

    cong_cu: list[Any] = []
    for ten in sorted(set(TOOL_ROLES) | {"run_python", "ask_research_agent"}):
        if ten not in ham:  # pragma: no cover - ma tran quyen va bang ham phai khop
            continue
        if is_allowed(ten, role):
            cong_cu.append(
                StructuredTool.from_function(func=ham[ten], name=ten, description=MO_TA[ten])
            )
        else:
            cong_cu.append(
                StructuredTool.from_function(
                    func=make_denied_tool(ten, role),
                    name=ten,
                    description=MO_TA[ten],
                )
            )
    return cong_cu
