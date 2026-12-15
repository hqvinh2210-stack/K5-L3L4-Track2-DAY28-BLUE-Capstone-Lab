"""Ma tran quyen cong cu. Nguon su that: docs/API-SPEC.md muc "Ma tran quyen cong cu".

Ca A va B deu import file nay. Backend va TUNG MCP server tu kiem lai,
khong tin lan nhau (docs/ARCHITECTURE.md muc "Hai lop phan quyen").
"""

from typing import Final

from shared.contracts.identity import Role

TOOL_ROLES: Final[dict[str, frozenset[Role]]] = {
    "describe_dataset": frozenset({"viewer", "analyst", "admin", "research"}),
    "read_crm": frozenset({"viewer", "analyst", "admin"}),
    "read_erp": frozenset({"analyst", "admin"}),
    "query_gold": frozenset({"viewer", "analyst", "admin"}),
    "get_lineage": frozenset({"viewer", "analyst", "admin"}),
    "search_documents": frozenset({"viewer", "analyst", "admin", "research"}),
    "get_document": frozenset({"viewer", "analyst", "admin", "research"}),
    "create_credit_request": frozenset({"analyst", "admin"}),
    "run_python": frozenset({"viewer", "analyst", "admin"}),
    "ask_research_agent": frozenset({"analyst", "admin"}),
}

DOCUMENT_ROLE_RANK: Final[dict[Role, int]] = {
    "viewer": 0,
    "research": 0,
    "analyst": 1,
    "admin": 2,
}
"""Thu bac tai lieu: viewer < analyst < admin.

Role `research` doc o muc `viewer`: de bai khong dinh nghia thu bac cho vai tro nay,
nhom chon muc thap nhat de research-agent khong leo thang quyen. Ghi vao bao cao muc 6.
"""


def is_known_tool(tool: str) -> bool:
    """Tool la lo -> agent-api tra 404, khong phai 403."""
    return tool in TOOL_ROLES


def is_allowed(tool: str, role: Role) -> bool:
    """True khi `role` duoc goi `tool`. Tool la tra False."""
    return role in TOOL_ROLES.get(tool, frozenset())


def allowed_tools(role: Role) -> frozenset[str]:
    """Tap cong cu ma `role` duoc goi, dung de loc danh sach tool cho agent."""
    return frozenset(tool for tool, roles in TOOL_ROLES.items() if role in roles)


def can_read_document(min_role: Role, role: Role) -> bool:
    """True khi `role` duoc doc tai lieu co `min_role`. Loc nay phai nam TRONG truy van Qdrant."""
    return DOCUMENT_ROLE_RANK[role] >= DOCUMENT_ROLE_RANK[min_role]
