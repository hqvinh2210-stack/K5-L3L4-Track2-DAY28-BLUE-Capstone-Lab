"""Runner va gateway gia de test tang HTTP ma khong can mo hinh that."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from services.agent_api.routes import ToolGateway, create_app
from services.agent_api.runner import AgentTurn
from shared.contracts.chat import Interrupt, ThreadInfo
from shared.contracts.identity import Claims
from shared.contracts.sandbox import Probe

ANALYST_PASSWORD = "mat-khau-analyst"
VIEWER_PASSWORD = "mat-khau-viewer"


class FakeRunner:
    def __init__(self, turn: AgentTurn | None = None) -> None:
        self.turn = turn or AgentTurn(answer="Da tra loi", tool_calls=["read_crm"])
        self.invocations: list[tuple[str, str, str]] = []
        self.resumes: list[tuple[str, str, bool]] = []
        self.threads: dict[str, ThreadInfo] = {}

    async def invoke(self, claims: Claims, thread_key: str, message: str) -> AgentTurn:
        self.invocations.append((claims.sub, thread_key, message))
        return self.turn

    async def resume(self, claims: Claims, thread_key: str, approve: bool) -> AgentTurn:
        self.resumes.append((claims.sub, thread_key, approve))
        return AgentTurn(answer="Da ghi R-1" if approve else "Nguoi duyet da tu choi")

    async def thread_info(self, thread_key: str) -> ThreadInfo | None:
        return self.threads.get(thread_key)


class FakeGateway(ToolGateway):
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, object], str]] = []

    async def call_tool(self, tool: str, args: dict[str, object], user_token: str) -> object:
        self.calls.append((tool, args, user_token))
        return {"rows": [{"account_id": "C-1042"}], "gold_version": 7}

    async def sandbox_probe(self) -> Probe:
        return Probe(kernel="7.0.0-48-generic", runtime="runc")


@pytest.fixture
def runner() -> FakeRunner:
    return FakeRunner()


@pytest.fixture
def gateway() -> FakeGateway:
    return FakeGateway()


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch, runner: FakeRunner, gateway: FakeGateway) -> TestClient:
    monkeypatch.setenv("ANALYST_PASSWORD", ANALYST_PASSWORD)
    monkeypatch.setenv("VIEWER_PASSWORD", VIEWER_PASSWORD)
    return TestClient(create_app(runner, gateway))


def dang_nhap(client: TestClient, username: str, password: str) -> dict[str, str]:
    phan_hoi = client.post("/auth/login", json={"username": username, "password": password})
    assert phan_hoi.status_code == 200, phan_hoi.text
    return {"Authorization": f"Bearer {phan_hoi.json()['access_token']}"}


def interrupt_mau() -> Interrupt:
    return Interrupt(
        action="create_credit_request",
        account_id="C-1042",
        requested_vnd=3_000_000_000,
        reason="Khach da thanh toan 12 don trong 90 ngay",
        message="Can duyet truoc khi ghi ERP",
    )
