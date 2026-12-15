"""Hop dong cho luong tao yeu cau nang han muc (mcp-actions, agent-api, test)."""

from typing import Literal

from pydantic import Field

from shared.contracts.base import Contract

ACCOUNT_ID_PATTERN = r"^C-[0-9]+$"
REQUEST_ID_PATTERN = r"^R-[0-9]+$"

MAX_REQUESTED_VND = 5_000_000_000
"""Tran cua MOT YEU CAU nang han muc. Khac tran han muc hien tai theo phan khuc."""


class CreditIntent(Contract):
    """Y dinh do nguoi dung neu ra, chua co khoa chong ghi trung."""

    account_id: str = Field(pattern=ACCOUNT_ID_PATTERN)
    requested_vnd: int = Field(gt=0, le=MAX_REQUESTED_VND)
    reason: str = Field(min_length=1)


class CreditCommand(CreditIntent):
    """Lenh thuc su gui sang mcp-actions sau khi da duoc nguoi co quyen duyet."""

    idempotency_key: str = Field(min_length=8, max_length=80)


class CreditResult(Contract):
    """Ket qua mcp-actions tra ve."""

    request_id: str = Field(pattern=REQUEST_ID_PATTERN)
    status: Literal["submitted", "approved", "rejected"]
    created: bool
    idempotent_replay: bool
