"""Hop dong cua agent-api. Nguon su that: docs/API-SPEC.md muc "agent-api (28101)"."""

from typing import Literal

from pydantic import Field

from shared.contracts.base import Contract
from shared.contracts.credit import ACCOUNT_ID_PATTERN, MAX_REQUESTED_VND


class ChatRequest(Contract):
    message: str = Field(min_length=1)
    thread_id: str | None = None


class Interrupt(Contract):
    """Thong tin gui cho nguoi duyet khi agent tam dung truoc buoc ghi."""

    action: Literal["create_credit_request"]
    account_id: str = Field(pattern=ACCOUNT_ID_PATTERN)
    requested_vnd: int = Field(gt=0, le=MAX_REQUESTED_VND)
    reason: str = Field(min_length=1)
    message: str = Field(min_length=1)


class ChatResponse(Contract):
    """`tool_calls` dung TEN NGAN: read_crm, khong phai mcp_data-read_crm."""

    thread_id: str = Field(min_length=1)
    status: Literal["done", "approval_required"]
    answer: str
    tool_calls: list[str]
    denied_tools: list[str]
    interrupt: Interrupt | None = None


class ResumeRequest(Contract):
    thread_id: str = Field(min_length=1)
    approve: bool


class ThreadInfo(Contract):
    thread_id: str = Field(min_length=1)
    messages: int = Field(ge=0)
    checkpoint_id: str = Field(min_length=1)
    last: list[str]
