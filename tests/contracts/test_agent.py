"""Spec 01: moi model cua B parse duoc fixture hop le va TU CHOI fixture sai."""

import json
import pathlib

import pytest
from pydantic import BaseModel, ValidationError

from shared.contracts.chat import ChatResponse
from shared.contracts.credit import CreditResult
from shared.contracts.identity import Claims
from shared.contracts.research import AgentCard, ResearchAnswer
from shared.contracts.sandbox import RunResult

FIXTURES = pathlib.Path(__file__).resolve().parents[1] / "fixtures" / "agent"

MODELS: dict[str, type[BaseModel]] = {
    "claims_viewer.json": Claims,
    "claims_analyst.json": Claims,
    "claims_admin.json": Claims,
    "claims_research.json": Claims,
    "chat_done.json": ChatResponse,
    "chat_approval_required.json": ChatResponse,
    "credit_result_created.json": CreditResult,
    "credit_result_replay.json": CreditResult,
    "run_result_ok.json": RunResult,
    "run_result_timeout.json": RunResult,
    "agent_card.json": AgentCard,
    "research_answer.json": ResearchAnswer,
}


def _load(path: pathlib.Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", sorted(MODELS))
def test_fixture_hop_le_parse_duoc(name: str) -> None:
    model = MODELS[name]
    obj = model.model_validate(_load(FIXTURES / name))
    assert model.model_validate(json.loads(obj.model_dump_json())) == obj


@pytest.mark.parametrize("name", sorted(MODELS))
def test_fixture_sai_bi_tu_choi(name: str) -> None:
    model = MODELS[name]
    with pytest.raises(ValidationError):
        model.model_validate(_load(FIXTURES / "invalid" / name))


def test_moi_fixture_deu_co_ban_sai() -> None:
    valid = {p.name for p in FIXTURES.glob("*.json")}
    invalid = {p.name for p in (FIXTURES / "invalid").glob("*.json")}
    assert valid == invalid == set(MODELS)


def test_tool_calls_dung_ten_ngan() -> None:
    response = ChatResponse.model_validate(_load(FIXTURES / "chat_done.json"))
    assert all("-" not in name and "." not in name for name in response.tool_calls)


def test_approval_required_co_interrupt_du_truong() -> None:
    response = ChatResponse.model_validate(_load(FIXTURES / "chat_approval_required.json"))
    assert response.status == "approval_required"
    assert response.interrupt is not None
    assert response.interrupt.action == "create_credit_request"


def test_replay_giu_nguyen_request_id() -> None:
    created = CreditResult.model_validate(_load(FIXTURES / "credit_result_created.json"))
    replay = CreditResult.model_validate(_load(FIXTURES / "credit_result_replay.json"))
    assert created.request_id == replay.request_id
    assert created.created is True and created.idempotent_replay is False
    assert replay.created is False and replay.idempotent_replay is True
