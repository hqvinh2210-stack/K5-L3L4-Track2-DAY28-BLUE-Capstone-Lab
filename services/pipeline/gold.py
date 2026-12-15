import duckdb

from services.pipeline import silver
from services.pipeline.storage import Lake

STATE = "state/gold.json"

ACCOUNT_FACTS = """
SELECT a.id AS account_id, a.region, a.credit_vnd,
       coalesce(o.confirmed_count, 0)::BIGINT AS confirmed_count,
       coalesce(o.confirmed_total_vnd, 0)::BIGINT AS confirmed_total_vnd,
       coalesce(r.open_request_count, 0)::BIGINT AS open_request_count
FROM accounts a
LEFT JOIN (
    SELECT account_id, count(*) AS confirmed_count, sum(amount_vnd) AS confirmed_total_vnd
    FROM orders WHERE status IN ('confirmed', 'paid') GROUP BY account_id
) o ON a.id = o.account_id
LEFT JOIN (
    SELECT account_id, count(*) AS open_request_count
    FROM credit_requests WHERE status = 'submitted' GROUP BY account_id
) r ON a.id = r.account_id
ORDER BY account_id
"""


def build(lake: Lake) -> tuple[bool, dict[str, int]]:
    state = silver.snapshot(lake)
    source = state.bronze_version
    report = lake.get(f"contracts/cdc/{source}.json")
    if report is None or report["failed"]:
        raise LookupError("contract has not passed for this Silver snapshot")
    with duckdb.connect(config={"threads": 2, "memory_limit": "512MB"}) as db:
        for name, version in state.versions.items():
            db.register(name, lake.read(f"silver/{name}", version))
        accounts = db.sql(ACCOUNT_FACTS).to_arrow_table()
        db.register("facts", accounts)
        regions = db.sql("""
            SELECT region, count(*)::BIGINT AS account_count, sum(credit_vnd)::BIGINT AS credit_vnd,
                   sum(confirmed_count)::BIGINT AS confirmed_count,
                   sum(confirmed_total_vnd)::BIGINT AS confirmed_total_vnd,
                   sum(open_request_count)::BIGINT AS open_request_count
            FROM facts GROUP BY region ORDER BY region
        """).to_arrow_table()
    account_version, account_changed = lake.write("gold/account_facts", accounts)
    region_version, region_changed = lake.write("gold/region_summary", regions)
    lake.put(
        STATE,
        {
            "gold_version": account_version,
            "region_version": region_version,
            "bronze_version": source,
        },
    )
    return account_changed or region_changed, {
        "gold/account_facts": len(accounts),
        "gold/region_summary": len(regions),
    }
