"""Duyet nguoi truoc khi ghi, va khoa chong ghi trung on dinh theo Y DINH."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Final, Literal

from pydantic import ValidationError

from shared.contracts.chat import Interrupt
from shared.contracts.credit import CreditIntent

ACTION: Final[Literal["create_credit_request"]] = "create_credit_request"

THAM_SO_SAI: Final[str] = "THAM SO KHONG HOP LE"
TU_CHOI: Final[str] = "Nguoi duyet da tu choi"


@dataclass(frozen=True, slots=True)
class ApprovalDecision:
    approved: bool
    by: str


def make_idempotency_key(thread_key: str, intent: CreditIntent) -> str:
    """Khoa on dinh theo Y DINH, khong theo lan goi.

    Cung thread + cung ma khach + cung so tien + cung ly do -> cung khoa, nen goi lai
    bao nhieu lan cung chi tao mot dong trong ERP. Doi bat ky truong nao -> khoa khac.
    """
    payload = json.dumps(
        [thread_key, intent.account_id, intent.requested_vnd, intent.reason],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:64]


def validate_intent(
    account_id: str, requested_vnd: int, reason: str
) -> tuple[CreditIntent | None, str | None]:
    """Kiem tham so TRUOC khi lam phien nguoi duyet. Tra (intent, thong_diep_loi)."""
    try:
        return CreditIntent(account_id=account_id, requested_vnd=requested_vnd, reason=reason), None
    except ValidationError as exc:
        chi_tiet = "; ".join(
            f"{'.'.join(str(p) for p in loi['loc'])}: {loi['msg']}" for loi in exc.errors()
        )
        return None, f"{THAM_SO_SAI}: {chi_tiet}"


def build_interrupt(intent: CreditIntent) -> Interrupt:
    """Thong tin gui cho nguoi duyet. Khong chua token hay du lieu nhay cam."""
    return Interrupt(
        action=ACTION,
        account_id=intent.account_id,
        requested_vnd=intent.requested_vnd,
        reason=intent.reason,
        message=(
            f"Can duyet: tao yeu cau nang han muc {intent.requested_vnd:,} VND cho "
            f"{intent.account_id}. Ly do: {intent.reason}"
        ).replace(",", "."),
    )
