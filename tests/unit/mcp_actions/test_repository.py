"""Spec 03: idempotency dua tren UNIQUE, ma yeu cau suy tu khoa."""

import pathlib
import re
import sqlite3

import pytest

from services.mcp_actions.repository import (
    AccountNotFound,
    CreditRequestRepository,
    make_request_id,
)
from tests.unit.mcp_actions.conftest import dem_dong


def test_ma_yeu_cau_xac_dinh_theo_khoa() -> None:
    assert make_request_id("khoa-abc-123") == make_request_id("khoa-abc-123")
    assert make_request_id("khoa-abc-123") != make_request_id("khoa-abc-124")
    assert re.fullmatch(r"R-[0-9]+", make_request_id("khoa-abc-123"))


def test_ghi_lan_dau_tao_dung_mot_dong(
    repository: CreditRequestRepository, db_path: pathlib.Path
) -> None:
    stored = repository.create_credit_request("C-1042", 3_000_000_000, "Mo rong kho", "khoa-0001")

    assert stored.created is True
    assert stored.status == "submitted"
    assert stored.request_id == make_request_id("khoa-0001")
    assert dem_dong(db_path) == 1


def test_goi_lai_cung_khoa_tra_cung_ma_va_khong_them_dong(
    repository: CreditRequestRepository, db_path: pathlib.Path
) -> None:
    dau = repository.create_credit_request("C-1042", 3_000_000_000, "Mo rong kho", "khoa-0002")
    lap = repository.create_credit_request("C-1042", 3_000_000_000, "Mo rong kho", "khoa-0002")

    assert dau.request_id == lap.request_id
    assert dau.created is True
    assert lap.created is False
    assert dem_dong(db_path) == 1


def test_khoa_khac_tao_dong_khac(
    repository: CreditRequestRepository, db_path: pathlib.Path
) -> None:
    repository.create_credit_request("C-1042", 3_000_000_000, "Ly do A", "khoa-0003")
    repository.create_credit_request("C-1042", 3_000_000_000, "Ly do A", "khoa-0004")
    assert dem_dong(db_path) == 2


def test_dong_thoi_cung_khoa_van_mot_dong(
    repository: CreditRequestRepository, db_path: pathlib.Path
) -> None:
    """Gia lap tranh chap: mot ket noi khac chen dong truoc khi ta ghi."""
    with sqlite3.connect(db_path) as khac:
        khac.execute(
            "INSERT INTO credit_requests "
            "(id, account_id, requested_vnd, reason, status, idempotency_key, updated_at) "
            "VALUES (?, ?, ?, ?, 'submitted', ?, ?)",
            (make_request_id("khoa-dua"), "C-1042", 3_000_000_000, "Ly do", "khoa-dua", "now"),
        )

    stored = repository.create_credit_request("C-1042", 3_000_000_000, "Ly do", "khoa-dua")

    assert stored.created is False
    assert stored.request_id == make_request_id("khoa-dua")
    assert dem_dong(db_path) == 1


def test_tai_khoan_khong_ton_tai_thi_khong_ghi(
    repository: CreditRequestRepository, db_path: pathlib.Path
) -> None:
    with pytest.raises(AccountNotFound, match="C-9999"):
        repository.create_credit_request("C-9999", 1_000_000, "Ly do", "khoa-0005")
    assert dem_dong(db_path) == 0
