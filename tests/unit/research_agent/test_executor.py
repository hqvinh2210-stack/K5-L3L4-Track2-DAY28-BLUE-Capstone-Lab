"""Spec 06: working -> tim -> tong hop -> completed; moi loi deu ve failed."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from a2a.server.events import EventQueue
from a2a.types import TaskState

from services.research_agent.executor import KHONG_TIM_THAY, PolicyResearchExecutor
from services.research_agent.knowledge import FoundDocument
from tests.unit.research_agent.conftest import FakeSearch, FakeSummarizer


class FakeContext:
    """RequestContext toi gian: chi can task_id, context_id, current_task, input."""

    def __init__(self, question: str) -> None:
        self.task_id = "task-1"
        self.context_id = "ctx-1"
        self.current_task = None
        self._question = question

    def get_user_input(self, delimiter: str = "\n") -> str:
        return self._question


class GhiSuKien(EventQueue):
    def __init__(self) -> None:
        self.events: list[Any] = []

    async def enqueue_event(self, event: Any) -> None:
        self.events.append(event)

    def close(self) -> None:
        pass


def chay(executor: PolicyResearchExecutor, question: str) -> GhiSuKien:
    queue = GhiSuKien()
    asyncio.run(executor.execute(FakeContext(question), queue))  # type: ignore[arg-type]
    return queue


def trang_thai(queue: GhiSuKien) -> list[str]:
    """Trang thai la enum proto (so nguyen) -> doi sang ten de assert doc duoc."""
    ten: list[str] = []
    for event in queue.events:
        state = getattr(getattr(event, "status", None), "state", None)
        if state is not None:
            ten.append(TaskState.Name(state))
    return ten


def artifact_names(queue: GhiSuKien) -> list[str]:
    return [
        event.artifact.name
        for event in queue.events
        if getattr(event, "artifact", None) is not None
    ]


def test_tac_vu_hoan_thanh_va_co_hai_artifact(tai_lieu: list[FoundDocument]) -> None:
    search = FakeSearch(tai_lieu)
    summarizer = FakeSummarizer()
    queue = chay(PolicyResearchExecutor(search, summarizer), "Tran han muc theo phan khuc?")

    assert search.calls == [("Tran han muc theo phan khuc?", 4)]
    assert summarizer.calls == [("Tran han muc theo phan khuc?", 2)]
    assert artifact_names(queue) == ["answer", "sources"]
    assert "COMPLETED" in trang_thai(queue)[-1].upper()


def test_khong_co_tai_lieu_thi_noi_that_khong_bia(tai_lieu: list[FoundDocument]) -> None:
    summarizer = FakeSummarizer()
    queue = chay(PolicyResearchExecutor(FakeSearch([]), summarizer), "Cau hoi vo nghia")

    assert summarizer.calls == []  # khong goi LLM khi khong co nguon
    noi_dung = [
        part.text
        for event in queue.events
        if getattr(event, "artifact", None) is not None
        for part in event.artifact.parts
    ]
    assert KHONG_TIM_THAY in noi_dung
    assert "COMPLETED" in trang_thai(queue)[-1].upper()


def test_mcp_hong_thi_tac_vu_failed_khong_treo(tai_lieu: list[FoundDocument]) -> None:
    search = FakeSearch(loi=ConnectionError("mcp-knowledge khong phan hoi"))
    queue = chay(PolicyResearchExecutor(search, FakeSummarizer()), "Tran han muc?")

    assert "FAILED" in trang_thai(queue)[-1].upper()
    assert artifact_names(queue) == []


def test_llm_hong_thi_tac_vu_failed(tai_lieu: list[FoundDocument]) -> None:
    class SummarizerHong:
        async def summarize(self, question: str, documents: list[FoundDocument]) -> str:
            raise TimeoutError("LiteLLM qua han")

    queue = chay(PolicyResearchExecutor(FakeSearch(tai_lieu), SummarizerHong()), "Tran?")
    assert "FAILED" in trang_thai(queue)[-1].upper()


def test_cau_hoi_rong_thi_failed() -> None:
    queue = chay(PolicyResearchExecutor(FakeSearch([]), FakeSummarizer()), "   ")
    assert "FAILED" in trang_thai(queue)[-1].upper()


def test_khong_co_cong_cu_ghi() -> None:
    """research-agent khong duoc cap bat ky duong nao de tao yeu cau han muc."""
    import services.research_agent.executor as module

    ma_nguon = module.__file__ or ""
    assert ma_nguon
    with open(ma_nguon, encoding="utf-8") as f:
        noi_dung = f.read()
    assert "create_credit_request" not in noi_dung.replace(
        "khong goi create_credit_request", ""
    ).replace("create_credit_request)", "")


@pytest.mark.parametrize("top_k", [1, 4, 8])
def test_top_k_duoc_ton_trong(tai_lieu: list[FoundDocument], top_k: int) -> None:
    search = FakeSearch(tai_lieu)
    chay(PolicyResearchExecutor(search, FakeSummarizer(), top_k=top_k), "Tran?")
    assert search.calls[0][1] == top_k
