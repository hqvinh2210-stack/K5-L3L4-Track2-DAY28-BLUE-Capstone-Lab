import json
from pathlib import Path

import pyarrow as pa
import pytest

from seed.generate import generate
from services.pipeline import bronze, checks, gold, publish, silver
from services.pipeline.storage import Lake

ACCOUNTS, ORDERS, REQUESTS = bronze.TOPICS
STAMP = "2025-01-01T00:00:00Z"


def row(topic: str, key: str, offset: int, payload: dict[str, object] | None) -> dict[str, object]:
    return bronze.event_row(
        topic,
        0,
        offset,
        json.dumps({"id": key}).encode(),
        json.dumps(
            {
                "op": "d" if payload is None else "u",
                "source": {"ts_ms": 1_735_689_600_000},
                "after": payload,
            }
        ).encode(),
    )


def account(credit: int) -> dict[str, object]:
    return {
        "id": "C-1",
        "display_name": "Công ty thử",
        "region": "Tây Bắc",
        "segment": "sme",
        "status": "active",
        "credit_vnd": credit,
        "updated_at": STAMP,
    }


def initial_events() -> list[dict[str, object]]:
    return [
        row(ACCOUNTS, "C-1", 0, account(1_000_000)),
        row(ACCOUNTS, "C-2", 1, account(2_000_000) | {"id": "C-2"}),
        row(
            ORDERS,
            "O-1",
            0,
            {
                "id": "O-1",
                "account_id": "C-1",
                "amount_vnd": 8_000_000,
                "status": "paid",
                "updated_at": STAMP,
            },
        ),
        row(
            REQUESTS,
            "R-1",
            0,
            {
                "id": "R-1",
                "account_id": "C-1",
                "requested_vnd": 1_000_000,
                "reason": "Test",
                "status": "submitted",
                "idempotency_key": "seed-key",
                "updated_at": STAMP,
            },
        ),
    ]


def test_seed_is_repeatable_and_seed_sensitive() -> None:
    assert generate(28) == generate(28)
    assert generate(29) != generate(28)


def test_published_contract_and_delete(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lake = Lake(tmp_path)
    serving = {}

    def sync(rows) -> None:
        serving.clear()
        serving.update((item.account_id, item) for item in rows)

    monkeypatch.setattr(publish, "sync_serving", sync)

    def append(*rows: dict[str, object]) -> None:
        lake.write("bronze/cdc", pa.Table.from_pylist(rows, schema=bronze.SCHEMA), append=True)

    append(*initial_events())
    silver.build(lake)
    assert checks.check_cdc(lake) >= 15
    gold.build(lake)
    assert publish.publish(lake) == (True, 2)
    first = publish.publication(lake)
    assert serving["C-1"].confirmed_total_vnd == 8_000_000
    assert serving["C-1"].open_request_count == 1
    assert not silver.build(lake)[0] and not gold.build(lake)[0]
    assert publish.publish(lake) == (False, 0)

    append(row(ACCOUNTS, "C-1", 2, account(401_000_000)))
    silver.build(lake)
    with pytest.raises(checks.ContractViolation, match="Data contract failed"):
        checks.check_cdc(lake)
    with pytest.raises(LookupError):
        gold.build(lake)
    assert publish.publication(lake) == first
    assert lake.get("quarantine/contracts/1.json")["failed"][0]["id"] == "account_segment_cap"

    append(row(ACCOUNTS, "C-1", 3, account(20_000_000)), row(ACCOUNTS, "C-2", 4, None))
    silver.build(lake)
    checks.check_cdc(lake)
    gold.build(lake)
    assert publish.publish(lake) == (True, 1)
    assert publish.publication(lake).gold_version > first.gold_version
    assert list(serving) == ["C-1"]
    assert serving["C-1"].credit_vnd == 20_000_000
