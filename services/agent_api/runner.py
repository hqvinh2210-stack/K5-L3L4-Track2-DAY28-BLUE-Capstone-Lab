"""Giao dien chay agent. Routes phu thuoc giao dien nay, khong phu thuoc LangGraph.

Nho vay tang HTTP (quyen, thread, ma loi) test duoc ma khong can mo hinh that,
con LangGraphAgentRunner lo phan goi mo hinh va checkpoint.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from shared.contracts.chat import Interrupt, ThreadInfo
from shared.contracts.identity import Claims


class NoPendingApproval(Exception):
    """The thread has no interrupted write that can be approved."""


@dataclass(frozen=True, slots=True)
class AgentTurn:
    """Ket qua mot luot: hoac tra loi xong, hoac dung lai cho nguoi duyet."""

    answer: str
    tool_calls: list[str] = field(default_factory=list)
    denied_tools: list[str] = field(default_factory=list)
    interrupt: Interrupt | None = None

    @property
    def status(self) -> str:
        return "approval_required" if self.interrupt is not None else "done"


class AgentRunner(Protocol):
    async def invoke(self, claims: Claims, thread_key: str, message: str) -> AgentTurn: ...

    async def resume(self, claims: Claims, thread_key: str, approve: bool) -> AgentTurn: ...

    async def thread_info(self, thread_key: str) -> ThreadInfo | None: ...
