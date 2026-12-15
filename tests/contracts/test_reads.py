from pathlib import Path

import pytest
from pydantic import ValidationError

from shared.contracts.documents import SourceDocument
from shared.contracts.gold import AccountFacts
from shared.contracts.pipeline import StepRequest
from shared.role_a.knowledge import document_filter

FIXTURE = Path(__file__).parents[1] / "fixtures" / "reads" / "account_facts.json"


def test_gold_contract_is_strict() -> None:
    valid = AccountFacts.model_validate_json(FIXTURE.read_bytes())
    assert valid.confirmed_total_vnd == 34_000_000
    for invalid in ({"credit_vnd": "14"}, {"gold_version": -1}, {"new_field": True}):
        with pytest.raises(ValidationError):
            AccountFacts.model_validate(valid.model_dump() | invalid)


def test_document_contract_and_qdrant_access() -> None:
    statement = document_filter("research", "credit", "DOC-CREDIT-01").model_dump(exclude_none=True)
    assert statement["must"] == [
        {"key": "min_role", "match": {"any": ["viewer"]}},
        {"key": "category", "match": {"value": "credit"}},
        {"key": "doc_id", "match": {"value": "DOC-CREDIT-01"}},
    ]
    with pytest.raises(ValidationError):
        SourceDocument(
            id="DOC-CREDIT-01", title=" ", category="credit", min_role="viewer", content="x"
        )


def test_step_request_rejects_empty_run_id() -> None:
    with pytest.raises(ValidationError):
        StepRequest(airflow_run_id=" ")
