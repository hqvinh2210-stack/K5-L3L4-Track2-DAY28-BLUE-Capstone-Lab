"""Spec 05: xac thuc bearer, gioi han do dai code, metrics theo outcome."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from services.sandbox_runner.api import create_app, outcome_of
from services.sandbox_runner.runner import SandboxRunner, SandboxSettings
from shared.contracts.sandbox import MAX_CODE_LENGTH, RunResult
from tests.unit.sandbox_runner.conftest import FakeContainer, FakeDocker

TOKEN = "sandbox-token-de-test"


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("SANDBOX_TOKEN", TOKEN)
    docker = FakeDocker(FakeContainer(exit_code=0, stdout=b"5050\n"))
    app = create_app(SandboxRunner(docker, SandboxSettings(timeout_seconds=1.0)))
    return TestClient(app)


def auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}"}


def test_health_khong_can_token(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_metrics_khong_can_token(client: TestClient) -> None:
    assert client.get("/metrics").status_code == 200


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer sai-token"}, {"Authorization": "Token " + TOKEN}],
)
def test_run_tu_choi_khi_thieu_hoac_sai_token(client: TestClient, headers: dict[str, str]) -> None:
    assert client.post("/run", json={"code": "print(1)"}, headers=headers).status_code == 401


def test_run_tra_ket_qua(client: TestClient) -> None:
    phan_hoi = client.post("/run", json={"code": "print(sum(range(1, 101)))"}, headers=auth())

    assert phan_hoi.status_code == 200
    ket_qua = RunResult.model_validate(phan_hoi.json())
    assert ket_qua.stdout == "5050\n"
    assert ket_qua.exit_code == 0


@pytest.mark.parametrize("code", ["", "x" * (MAX_CODE_LENGTH + 1)])
def test_code_ngoai_khoang_bi_tu_choi(client: TestClient, code: str) -> None:
    assert client.post("/run", json={"code": code}, headers=auth()).status_code == 422


def test_probe_can_token(client: TestClient) -> None:
    assert client.get("/probe").status_code == 401
    phan_hoi = client.get("/probe", headers=auth())
    assert phan_hoi.status_code == 200
    assert phan_hoi.json()["runtime"] in {"runc", "runsc"}


def test_nguoi_goi_khong_truyen_duoc_image(client: TestClient) -> None:
    phan_hoi = client.post(
        "/run",
        json={"code": "print(1)", "image": "alpine", "network": "bridge"},
        headers=auth(),
    )
    assert phan_hoi.status_code == 422


def test_outcome_phan_loai_dung() -> None:
    ok = RunResult(
        exit_code=0,
        timed_out=False,
        stdout="",
        stderr="",
        oom_killed=False,
        runtime="runc",
        seconds=0.1,
    )
    assert outcome_of(ok) == "ok"
    assert outcome_of(ok.model_copy(update={"exit_code": 1})) == "error"
    assert outcome_of(ok.model_copy(update={"timed_out": True, "exit_code": 137})) == "timeout"
