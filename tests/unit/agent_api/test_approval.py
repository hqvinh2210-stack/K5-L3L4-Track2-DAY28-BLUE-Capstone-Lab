"""Spec 04 CP5: khoa chong ghi trung on dinh theo y dinh, validate truoc khi hoi nguoi."""

from __future__ import annotations

from typing import Any

import pytest

from services.agent_api.agent import (
    TU_CHOI_PREFIX,
    denied_tool_names,
    hitl_wrapper,
    make_denied_tool,
)
from services.agent_api.approval import (
    THAM_SO_SAI,
    TU_CHOI,
    build_interrupt,
    make_idempotency_key,
    validate_intent,
)
from shared.contracts.credit import CreditIntent


def intent(**thay_doi: Any) -> CreditIntent:
    du_lieu: dict[str, Any] = {
        "account_id": "C-1042",
        "requested_vnd": 3_000_000_000,
        "reason": "Khach da thanh toan 12 don trong 90 ngay",
    }
    du_lieu.update(thay_doi)
    return CreditIntent(**du_lieu)


def test_cung_y_dinh_cung_khoa() -> None:
    a = make_idempotency_key("analyst:t-1", intent())
    b = make_idempotency_key("analyst:t-1", intent())
    assert a == b
    assert 8 <= len(a) <= 80


@pytest.mark.parametrize(
    "thay_doi",
    [{"account_id": "C-1043"}, {"requested_vnd": 2_000_000_000}, {"reason": "Ly do khac"}],
)
def test_doi_bat_ky_truong_nao_thi_khoa_khac(thay_doi: dict[str, Any]) -> None:
    assert make_idempotency_key("analyst:t-1", intent()) != make_idempotency_key(
        "analyst:t-1", intent(**thay_doi)
    )


def test_thread_khac_thi_khoa_khac() -> None:
    assert make_idempotency_key("analyst:t-1", intent()) != make_idempotency_key(
        "analyst:t-2", intent()
    )


@pytest.mark.parametrize(
    ("account_id", "requested_vnd", "reason"),
    [
        ("X-1042", 1_000_000, "Ly do"),
        ("C-1042", 0, "Ly do"),
        ("C-1042", -5, "Ly do"),
        ("C-1042", 5_000_000_001, "Ly do"),
        ("C-1042", 1_000_000, "   "),
    ],
)
def test_tham_so_sai_khong_lam_phien_nguoi_duyet(
    account_id: str, requested_vnd: int, reason: str
) -> None:
    da_hoi = False

    def interrupt_fn(_: dict[str, Any]) -> dict[str, Any]:
        nonlocal da_hoi
        da_hoi = True
        return {"approved": True}

    da_ghi: list[dict[str, Any]] = []

    def ghi(args: dict[str, Any]) -> str:
        da_ghi.append(args)
        return "ok"

    wrapper = hitl_wrapper("analyst:t-1", ghi, interrupt_fn)

    ket_qua = wrapper(account_id, requested_vnd, reason)

    assert THAM_SO_SAI in ket_qua
    assert da_hoi is False
    assert da_ghi == []


def test_duyet_thi_goi_cong_cu_voi_du_bon_truong() -> None:
    da_ghi: list[dict[str, Any]] = []

    def call_tool(args: dict[str, Any]) -> str:
        da_ghi.append(args)
        return "R-1 submitted"

    wrapper = hitl_wrapper("analyst:t-1", call_tool, lambda _: {"approved": True})
    ket_qua = wrapper("C-1042", 3_000_000_000, "Mo rong kho")

    assert ket_qua == "R-1 submitted"
    assert set(da_ghi[0]) == {"account_id", "requested_vnd", "reason", "idempotency_key"}
    assert da_ghi[0]["idempotency_key"] == make_idempotency_key(
        "analyst:t-1", intent(reason="Mo rong kho")
    )


def test_tu_choi_thi_khong_ghi_gi() -> None:
    da_ghi: list[dict[str, Any]] = []

    def ghi(args: dict[str, Any]) -> str:
        da_ghi.append(args)
        return "ok"

    wrapper = hitl_wrapper("analyst:t-1", ghi, lambda _: {"approved": False})

    assert wrapper("C-1042", 3_000_000_000, "Mo rong kho") == TU_CHOI
    assert da_ghi == []


def test_goi_lai_cung_y_dinh_cho_cung_khoa() -> None:
    da_ghi: list[dict[str, Any]] = []

    def ghi(args: dict[str, Any]) -> str:
        da_ghi.append(args)
        return "ok"

    wrapper = hitl_wrapper("analyst:t-1", ghi, lambda _: {"approved": True})

    wrapper("C-1042", 3_000_000_000, "Mo rong kho")
    wrapper("C-1042", 3_000_000_000, "Mo rong kho")

    assert da_ghi[0]["idempotency_key"] == da_ghi[1]["idempotency_key"]


def test_interrupt_du_truong_va_khong_lo_bi_mat() -> None:
    ngat = build_interrupt(intent())
    assert ngat.action == "create_credit_request"
    assert ngat.account_id == "C-1042"
    for cam in ("token", "sk-", "password"):
        assert cam not in ngat.message.lower()


def test_validate_intent_tra_loi_ro_truong() -> None:
    _, loi = validate_intent("C-1042", 0, "Ly do")
    assert loi is not None and "requested_vnd" in loi


def test_cong_cu_bi_cam_tra_ly_do_chu_khong_crash() -> None:
    denied = make_denied_tool("read_erp", "viewer")
    ket_qua = denied(account_id="C-1042")
    assert ket_qua.startswith(TU_CHOI_PREFIX)
    assert "read_erp" in ket_qua and "viewer" in ket_qua


def test_danh_sach_cong_cu_bi_tu_choi_theo_vai_tro() -> None:
    viewer = denied_tool_names("viewer")
    assert "read_erp" in viewer
    assert "create_credit_request" in viewer
    assert "ask_research_agent" in viewer
    assert "read_crm" not in viewer

    analyst = denied_tool_names("analyst")
    assert analyst == []

    research = denied_tool_names("research")
    assert "read_crm" in research and "run_python" in research
