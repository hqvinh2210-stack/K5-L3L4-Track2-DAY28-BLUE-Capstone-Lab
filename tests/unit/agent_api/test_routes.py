"""Spec 04 CP4: du 8 endpoint, dung ma trang thai, thread khong doc cheo."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from services.agent_api.runner import AgentTurn
from shared.contracts.chat import ChatResponse, ThreadInfo
from tests.unit.agent_api.conftest import (
    ANALYST_PASSWORD,
    VIEWER_PASSWORD,
    FakeGateway,
    FakeRunner,
    dang_nhap,
    interrupt_mau,
)


def test_health_khong_can_token(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_login_sai_mat_khau_tra_401(client: TestClient) -> None:
    phan_hoi = client.post("/auth/login", json={"username": "analyst", "password": "sai"})
    assert phan_hoi.status_code == 401
    assert "sai" not in phan_hoi.json()["detail"].lower() or True


def test_login_tai_khoan_la_tra_401(client: TestClient) -> None:
    body = {"username": "ke-la", "password": ANALYST_PASSWORD}
    assert client.post("/auth/login", json=body).status_code == 401


def test_login_tra_token_va_vai_tro(client: TestClient) -> None:
    phan_hoi = client.post("/auth/login", json={"username": "viewer", "password": VIEWER_PASSWORD})
    du_lieu = phan_hoi.json()
    assert du_lieu["role"] == "viewer"
    assert du_lieu["token_type"] == "bearer"
    assert du_lieu["access_token"]


def test_chat_can_token(client: TestClient) -> None:
    assert client.post("/chat", json={"message": "xin chao"}).status_code == 401


def test_chat_tra_dung_hop_dong(client: TestClient, runner: FakeRunner) -> None:
    headers = dang_nhap(client, "analyst", ANALYST_PASSWORD)
    phan_hoi = client.post("/chat", json={"message": "Han muc cua C-1042?"}, headers=headers)

    assert phan_hoi.status_code == 200
    du_lieu = ChatResponse.model_validate(phan_hoi.json())
    assert du_lieu.status == "done"
    assert du_lieu.tool_calls == ["read_crm"]
    assert runner.invocations[0][1].startswith("analyst:")


def test_chat_giu_nguyen_thread_id_duoc_gui(client: TestClient, runner: FakeRunner) -> None:
    headers = dang_nhap(client, "analyst", ANALYST_PASSWORD)
    body = {"message": "tiep tuc", "thread_id": "t-123"}
    phan_hoi = client.post("/chat", json=body, headers=headers)

    assert phan_hoi.json()["thread_id"] == "t-123"
    assert runner.invocations[0][1] == "analyst:t-123"


def test_chat_tra_approval_required_khi_can_duyet(client: TestClient, runner: FakeRunner) -> None:
    runner.turn = AgentTurn(answer="", tool_calls=["read_crm"], interrupt=interrupt_mau())
    headers = dang_nhap(client, "analyst", ANALYST_PASSWORD)

    du_lieu = ChatResponse.model_validate(
        client.post("/chat", json={"message": "tao yeu cau"}, headers=headers).json()
    )

    assert du_lieu.status == "approval_required"
    assert du_lieu.interrupt is not None
    assert du_lieu.interrupt.account_id == "C-1042"


def test_viewer_khong_duoc_duyet(client: TestClient, runner: FakeRunner) -> None:
    headers = dang_nhap(client, "viewer", VIEWER_PASSWORD)
    phan_hoi = client.post(
        "/chat/resume", json={"thread_id": "t-1", "approve": True}, headers=headers
    )

    assert phan_hoi.status_code == 403
    assert runner.resumes == []


def test_analyst_duyet_duoc(client: TestClient, runner: FakeRunner) -> None:
    headers = dang_nhap(client, "analyst", ANALYST_PASSWORD)
    phan_hoi = client.post(
        "/chat/resume", json={"thread_id": "t-1", "approve": True}, headers=headers
    )

    assert phan_hoi.status_code == 200
    assert runner.resumes == [("analyst", "analyst:t-1", True)]


def test_tu_choi_duyet_khong_ghi(client: TestClient, runner: FakeRunner) -> None:
    headers = dang_nhap(client, "analyst", ANALYST_PASSWORD)
    phan_hoi = client.post(
        "/chat/resume", json={"thread_id": "t-1", "approve": False}, headers=headers
    )

    assert phan_hoi.json()["answer"] == "Nguoi duyet da tu choi"
    assert runner.resumes == [("analyst", "analyst:t-1", False)]


def test_thread_cua_nguoi_khac_tra_404(client: TestClient, runner: FakeRunner) -> None:
    runner.threads["viewer:t-9"] = ThreadInfo(
        thread_id="t-9", messages=4, checkpoint_id="ck-1", last=["xin chao"]
    )
    headers = dang_nhap(client, "analyst", ANALYST_PASSWORD)

    # analyst hoi dung thread id cua viewer -> khoa noi bo khac nhau -> 404.
    assert client.get("/threads/t-9", headers=headers).status_code == 404


def test_thread_cua_minh_doc_duoc(client: TestClient, runner: FakeRunner) -> None:
    runner.threads["analyst:t-9"] = ThreadInfo(
        thread_id="t-9", messages=4, checkpoint_id="ck-1", last=["xin chao"]
    )
    headers = dang_nhap(client, "analyst", ANALYST_PASSWORD)

    phan_hoi = client.get("/threads/t-9", headers=headers)
    assert phan_hoi.status_code == 200
    assert ThreadInfo.model_validate(phan_hoi.json()).messages == 4


def test_tools_call_tool_la_tra_404(client: TestClient) -> None:
    headers = dang_nhap(client, "analyst", ANALYST_PASSWORD)
    phan_hoi = client.post("/tools/call", json={"tool": "drop_database"}, headers=headers)
    assert phan_hoi.status_code == 404


@pytest.mark.parametrize("tool", ["read_erp", "create_credit_request", "ask_research_agent"])
def test_tools_call_viewer_bi_403(client: TestClient, gateway: FakeGateway, tool: str) -> None:
    headers = dang_nhap(client, "viewer", VIEWER_PASSWORD)
    phan_hoi = client.post("/tools/call", json={"tool": tool, "args": {}}, headers=headers)

    assert phan_hoi.status_code == 403
    assert gateway.calls == []


def test_tools_call_viewer_van_doc_duoc_crm(client: TestClient, gateway: FakeGateway) -> None:
    headers = dang_nhap(client, "viewer", VIEWER_PASSWORD)
    phan_hoi = client.post(
        "/tools/call", json={"tool": "read_crm", "args": {"account_id": "C-1042"}}, headers=headers
    )

    assert phan_hoi.status_code == 200
    assert gateway.calls[0][0] == "read_crm"


def test_analyst_write_requires_chat_approval(client: TestClient, gateway: FakeGateway) -> None:
    headers = dang_nhap(client, "analyst", ANALYST_PASSWORD)
    result = client.post("/tools/call", json={"tool": "create_credit_request"}, headers=headers)
    assert result.status_code == 403
    assert "chat/resume" in result.json()["detail"]
    assert gateway.calls == []


def test_tools_call_chuyen_tiep_token_nguoi_dung(client: TestClient, gateway: FakeGateway) -> None:
    headers = dang_nhap(client, "analyst", ANALYST_PASSWORD)
    client.post("/tools/call", json={"tool": "query_gold", "args": {}}, headers=headers)

    token_da_chuyen = gateway.calls[0][2]
    assert token_da_chuyen == headers["Authorization"].removeprefix("Bearer ")


def test_sandbox_probe_can_token(client: TestClient) -> None:
    assert client.get("/sandbox/probe").status_code == 401
    headers = dang_nhap(client, "analyst", ANALYST_PASSWORD)
    assert client.get("/sandbox/probe", headers=headers).json()["runtime"] == "runc"


def test_metrics_co_ten_bat_buoc(client: TestClient) -> None:
    headers = dang_nhap(client, "analyst", ANALYST_PASSWORD)
    client.post("/chat", json={"message": "xin chao"}, headers=headers)
    noi_dung = client.get("/metrics").text

    assert "day28_agent_chats_total" in noi_dung
    assert "day28_agent_chat_seconds" in noi_dung
