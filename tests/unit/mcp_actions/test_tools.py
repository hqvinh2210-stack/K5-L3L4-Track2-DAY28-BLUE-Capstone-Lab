"""Spec 03: hai lop phan quyen, validate tham so, ket qua idempotent."""

import pathlib

import pytest

from services.mcp_actions.repository import AccountNotFound, CreditRequestRepository
from services.mcp_actions.tools import (
    TOOL_NAME,
    ToolDenied,
    ToolInvalidArgument,
    claims_from_headers,
    create_credit_request,
)
from shared.auth.jwt import issue
from shared.contracts.identity import Role
from tests.unit.mcp_actions.conftest import dem_dong


def headers_cua(role: Role, *, ten_header: str = "authorization") -> dict[str, str]:
    return {ten_header: f"Bearer {issue(f'user-{role}', role, 600)}"}


def test_analyst_tao_duoc_va_goi_lai_khong_them_dong(
    repository: CreditRequestRepository, db_path: pathlib.Path
) -> None:
    dau = create_credit_request(
        repository, headers_cua("analyst"), "C-1042", 3_000_000_000, "Mo rong kho", "khoa-tool-1"
    )
    lap = create_credit_request(
        repository, headers_cua("analyst"), "C-1042", 3_000_000_000, "Mo rong kho", "khoa-tool-1"
    )

    assert dau.created is True and dau.idempotent_replay is False
    assert lap.created is False and lap.idempotent_replay is True
    assert dau.request_id == lap.request_id
    assert dem_dong(db_path) == 1


@pytest.mark.parametrize("role", ["viewer", "research"])
def test_vai_tro_khong_duoc_phep_bi_tu_choi(
    repository: CreditRequestRepository, db_path: pathlib.Path, role: Role
) -> None:
    with pytest.raises(ToolDenied, match=TOOL_NAME):
        create_credit_request(
            repository, headers_cua(role), "C-1042", 1_000_000, "Ly do", "khoa-tool-2"
        )
    assert dem_dong(db_path) == 0


def test_admin_duoc_phep(repository: CreditRequestRepository, db_path: pathlib.Path) -> None:
    create_credit_request(
        repository, headers_cua("admin"), "C-1042", 1_000_000, "Ly do", "khoa-tool-3"
    )
    assert dem_dong(db_path) == 1


def test_header_chuyen_tiep_cua_gateway_cung_dung(
    repository: CreditRequestRepository, db_path: pathlib.Path
) -> None:
    headers = headers_cua("analyst", ten_header="x-mcp-actions-authorization")
    create_credit_request(repository, headers, "C-1042", 1_000_000, "Ly do", "khoa-tool-4")
    assert dem_dong(db_path) == 1


@pytest.mark.parametrize(
    "headers",
    [None, {}, {"authorization": "Bearer khong-phai-jwt"}, {"authorization": "Token abc"}],
)
def test_thieu_hoac_sai_token_bi_tu_choi(
    repository: CreditRequestRepository, db_path: pathlib.Path, headers: dict[str, str] | None
) -> None:
    with pytest.raises(ToolDenied):
        create_credit_request(repository, headers, "C-1042", 1_000_000, "Ly do", "khoa-tool-5")
    assert dem_dong(db_path) == 0


def test_khong_tin_tham_so_do_mo_hinh_sinh(repository: CreditRequestRepository) -> None:
    """Role nam trong token, khong co duong nao truyen role qua tham so cong cu."""
    import inspect

    tham_so = set(inspect.signature(create_credit_request).parameters)
    assert "role" not in tham_so and "sub" not in tham_so
    assert claims_from_headers(headers_cua("analyst")).role == "analyst"


@pytest.mark.parametrize(
    ("account_id", "requested_vnd", "reason", "key", "truong"),
    [
        ("C-1042", 0, "Ly do", "khoa-tool-6", "requested_vnd"),
        ("C-1042", 5_000_000_001, "Ly do", "khoa-tool-6", "requested_vnd"),
        ("X-1042", 1_000_000, "Ly do", "khoa-tool-6", "account_id"),
        ("C-1042", 1_000_000, "   ", "khoa-tool-6", "reason"),
        ("C-1042", 1_000_000, "Ly do", "ngan", "idempotency_key"),
        ("C-1042", 1_000_000, "Ly do", "x" * 81, "idempotency_key"),
    ],
)
def test_tham_so_sai_bi_chan_truoc_khi_cham_db(
    repository: CreditRequestRepository,
    db_path: pathlib.Path,
    account_id: str,
    requested_vnd: int,
    reason: str,
    key: str,
    truong: str,
) -> None:
    with pytest.raises(ToolInvalidArgument) as loi:
        create_credit_request(
            repository, headers_cua("analyst"), account_id, requested_vnd, reason, key
        )
    assert truong in str(loi.value)
    assert "THAM SO KHONG HOP LE" in str(loi.value)
    assert dem_dong(db_path) == 0


def test_tai_khoan_la_bao_loi_ro_rang(
    repository: CreditRequestRepository, db_path: pathlib.Path
) -> None:
    with pytest.raises(AccountNotFound):
        create_credit_request(
            repository, headers_cua("analyst"), "C-9999", 1_000_000, "Ly do", "khoa-tool-7"
        )
    assert dem_dong(db_path) == 0


def test_tran_mot_yeu_cau_dung_5_ty(
    repository: CreditRequestRepository, db_path: pathlib.Path
) -> None:
    create_credit_request(
        repository, headers_cua("analyst"), "C-1042", 5_000_000_000, "Ly do", "khoa-tool-8"
    )
    assert dem_dong(db_path) == 1
