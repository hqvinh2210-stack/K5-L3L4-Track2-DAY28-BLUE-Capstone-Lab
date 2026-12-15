"""Spec 06: card doc duoc khong can token, moi POST deu phai co A2A_TOKEN."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from services.research_agent.app import create_app
from services.research_agent.knowledge import FoundDocument
from tests.unit.research_agent.conftest import FakeSearch, FakeSummarizer

TOKEN = "a2a-token-de-test"


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch, tai_lieu: list[FoundDocument]) -> TestClient:
    monkeypatch.setenv("A2A_TOKEN", TOKEN)
    monkeypatch.setenv("A2A_PUBLIC_URL", "http://127.0.0.1:28111/")
    return TestClient(create_app(FakeSearch(tai_lieu), FakeSummarizer()))


def test_agent_card_cong_khai(client: TestClient) -> None:
    phan_hoi = client.get("/.well-known/agent-card.json")

    assert phan_hoi.status_code == 200
    card = phan_hoi.json()
    assert card["name"] == "research-agent"
    assert card["skills"][0]["id"] == "policy-research"


def test_health_va_metrics_cong_khai(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/metrics").status_code == 200


def test_post_khong_bearer_bi_tu_choi(client: TestClient) -> None:
    phan_hoi = client.post("/", json={"jsonrpc": "2.0", "id": 1, "method": "message/send"})
    assert phan_hoi.status_code == 401


def test_post_sai_bearer_bi_tu_choi(client: TestClient) -> None:
    phan_hoi = client.post(
        "/",
        json={"jsonrpc": "2.0", "id": 1, "method": "message/send"},
        headers={"Authorization": "Bearer sai-token"},
    )
    assert phan_hoi.status_code == 401


def test_post_dung_bearer_di_qua_duoc_middleware(client: TestClient) -> None:
    """Dung token thi khong con 401; noi dung JSON-RPC do SDK xu ly."""
    phan_hoi = client.post(
        "/",
        json={"jsonrpc": "2.0", "id": 1, "method": "message/send"},
        headers={"Authorization": f"Bearer {TOKEN}"},
    )
    assert phan_hoi.status_code != 401


def test_thieu_bien_a2a_token_thi_tu_choi(
    monkeypatch: pytest.MonkeyPatch, tai_lieu: list[FoundDocument]
) -> None:
    monkeypatch.setenv("A2A_TOKEN", TOKEN)
    client = TestClient(create_app(FakeSearch(tai_lieu), FakeSummarizer()))
    monkeypatch.delenv("A2A_TOKEN", raising=False)
    with pytest.raises(RuntimeError, match="A2A_TOKEN"):
        client.post("/", json={}, headers={"Authorization": "Bearer x"})
