"""Tim kiem va tong hop gia de test luong tac vu A2A."""

from __future__ import annotations

import pytest

from services.research_agent.knowledge import FoundDocument


class FakeSearch:
    def __init__(
        self, documents: list[FoundDocument] | None = None, loi: Exception | None = None
    ) -> None:
        self.documents = documents if documents is not None else []
        self.loi = loi
        self.calls: list[tuple[str, int]] = []

    async def search(self, question: str, top_k: int) -> list[FoundDocument]:
        self.calls.append((question, top_k))
        if self.loi is not None:
            raise self.loi
        return self.documents


class FakeSummarizer:
    def __init__(self, answer: str = "Tran han muc mid la 2 ty [DOC-CREDIT-01].") -> None:
        self.answer = answer
        self.calls: list[tuple[str, int]] = []

    async def summarize(self, question: str, documents: list[FoundDocument]) -> str:
        self.calls.append((question, len(documents)))
        return self.answer


@pytest.fixture
def tai_lieu() -> list[FoundDocument]:
    return [
        FoundDocument(
            doc_id="DOC-CREDIT-01",
            title="Tran han muc theo phan khuc",
            content="sme 400 trieu, mid 2 ty, enterprise 10 ty",
            score=0.91,
        ),
        FoundDocument(
            doc_id="DOC-CREDIT-03",
            title="Quy trinh duyet",
            content="Nguoi duyet phai khac nguoi tao",
            score=0.72,
        ),
    ]
