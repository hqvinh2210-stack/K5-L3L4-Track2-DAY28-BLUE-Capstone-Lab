"""Spec 01: ma tran quyen phai khop docs/API-SPEC.md tung o."""

import pytest

from shared.auth.permissions import (
    TOOL_ROLES,
    allowed_tools,
    can_read_document,
    is_allowed,
    is_known_tool,
)
from shared.contracts.identity import ROLES, Role

# (tool, viewer, analyst, admin, research) - chep tay tu bang trong docs/API-SPEC.md
MA_TRAN: list[tuple[str, bool, bool, bool, bool]] = [
    ("describe_dataset", True, True, True, True),
    ("read_crm", True, True, True, False),
    ("read_erp", False, True, True, False),
    ("query_gold", True, True, True, False),
    ("get_lineage", True, True, True, False),
    ("search_documents", True, True, True, True),
    ("get_document", True, True, True, True),
    ("create_credit_request", False, True, True, False),
    ("run_python", True, True, True, False),
    ("ask_research_agent", False, True, True, False),
]


@pytest.mark.parametrize(("tool", "viewer", "analyst", "admin", "research"), MA_TRAN)
def test_tung_o_cua_ma_tran(
    tool: str, viewer: bool, analyst: bool, admin: bool, research: bool
) -> None:
    assert is_allowed(tool, "viewer") is viewer
    assert is_allowed(tool, "analyst") is analyst
    assert is_allowed(tool, "admin") is admin
    assert is_allowed(tool, "research") is research


def test_du_10_cong_cu_khong_thua_khong_thieu() -> None:
    assert set(TOOL_ROLES) == {tool for tool, *_ in MA_TRAN}


def test_tool_la_khong_duoc_phep_va_khong_duoc_biet() -> None:
    assert is_known_tool("drop_database") is False
    assert is_allowed("drop_database", "admin") is False


def test_viewer_khong_ghi_duoc_va_khong_doc_duoc_erp() -> None:
    tools = allowed_tools("viewer")
    assert "create_credit_request" not in tools
    assert "read_erp" not in tools
    assert "ask_research_agent" not in tools
    assert "read_crm" in tools


def test_research_chi_doc_tai_lieu() -> None:
    assert allowed_tools("research") == {"describe_dataset", "search_documents", "get_document"}


@pytest.mark.parametrize("role", sorted(ROLES))
def test_moi_vai_tro_deu_doc_duoc_tai_lieu_viewer(role: str) -> None:
    assert can_read_document("viewer", role) is True  # type: ignore[arg-type]


def test_thu_bac_tai_lieu() -> None:
    assert can_read_document("analyst", "viewer") is False
    assert can_read_document("analyst", "research") is False
    assert can_read_document("analyst", "analyst") is True
    assert can_read_document("analyst", "admin") is True
    assert can_read_document("admin", "analyst") is False


def test_role_literal_du_bon_vai_tro() -> None:
    assert set(ROLES) == {"viewer", "analyst", "admin", "research"}
    role: Role = "analyst"
    assert role in ROLES
