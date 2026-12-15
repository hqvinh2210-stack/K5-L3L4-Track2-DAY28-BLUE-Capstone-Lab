import duckdb

from services.pipeline.storage import Lake
from shared.contracts.pipeline import SilverSnapshot

COMMON = {"id": "VARCHAR", "status": "VARCHAR", "updated_at": "TIMESTAMPTZ"}
COLUMNS = {
    "accounts": COMMON
    | {
        "display_name": "VARCHAR",
        "region": "VARCHAR",
        "segment": "VARCHAR",
        "credit_vnd": "BIGINT",
    },
    "orders": COMMON | {"account_id": "VARCHAR", "amount_vnd": "BIGINT"},
    "credit_requests": COMMON
    | {
        "account_id": "VARCHAR",
        "requested_vnd": "BIGINT",
        "reason": "VARCHAR",
        "idempotency_key": "VARCHAR",
    },
}
TOPIC = {
    "accounts": "vin.crm.accounts",
    "orders": "vin.erp.orders",
    "credit_requests": "vin.erp.credit_requests",
}
STATE = "state/silver.json"


def snapshot(lake: Lake) -> SilverSnapshot:
    state = lake.get(STATE)
    if state is None:
        raise LookupError(STATE)
    return SilverSnapshot.model_validate(state)


def build(lake: Lake) -> tuple[bool, dict[str, int]]:
    bronze = lake.delta("bronze/cdc")
    if bronze is None:
        raise LookupError("bronze/cdc")
    versions: dict[str, int] = {}
    counts: dict[str, int] = {}
    changed = False
    with duckdb.connect(config={"threads": 2, "memory_limit": "512MB"}) as db:
        db.register("events", bronze.to_pyarrow_table())
        for table, fields in COLUMNS.items():
            expressions = ", ".join(
                f"TRY_CAST(json_extract_string(after_json, '$.{name}') AS {sql_type}) AS {name}"
                for name, sql_type in fields.items()
            )
            result = db.execute(
                f"""
                SELECT {expressions}
                FROM (
                    SELECT *, row_number() OVER (
                        PARTITION BY key_id ORDER BY offset_id DESC
                    ) AS revision
                    FROM events WHERE topic = ?
                ) AS ranked
                WHERE revision = 1 AND op <> 'd'
                ORDER BY key_id
                """,
                [TOPIC[table]],
            ).to_arrow_table()
            if result is None:
                raise RuntimeError("DuckDB did not produce a Silver table")
            name = f"silver/{table}"
            versions[table], changed_table = lake.write(name, result)
            counts[name] = len(result)
            changed |= changed_table
    lake.put(STATE, {"bronze_version": bronze.version(), "versions": versions})
    return changed, counts
