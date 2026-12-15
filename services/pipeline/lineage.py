from datetime import UTC, datetime
from uuid import NAMESPACE_URL, uuid5

from services.pipeline.storage import Lake

IO = {
    "bronze": (["kafka:vin"], ["bronze/cdc"]),
    "silver": (["bronze/cdc"], ["silver/accounts", "silver/orders", "silver/credit_requests"]),
    "contract": (["silver/accounts", "silver/orders", "silver/credit_requests"], ["contracts/cdc"]),
    "gold": (
        ["silver/accounts", "silver/orders", "silver/credit_requests"],
        ["gold/account_facts", "gold/region_summary"],
    ),
    "publish": (
        ["gold/account_facts", "gold/region_summary"],
        ["serving.account_features", "manifests/latest.json"],
    ),
    "docs_bronze": (["seed/policies"], ["bronze/documents"]),
    "docs_silver": (["bronze/documents"], ["silver/documents"]),
    "docs_contract": (["silver/documents"], ["contracts/documents"]),
    "docs_embed": (["silver/documents"], ["qdrant:docs"]),
}


def record(lake: Lake, run: str, step: str, event: str, rows_by_output: dict[str, int]) -> None:
    now = datetime.now(UTC)
    performed = uuid5(NAMESPACE_URL, f"vin-day28/{run}/{step}")
    inputs, outputs = IO[step]
    lake.put(
        f"lineage/{now:%Y%m%d}/{now:%H%M%S%f}-{performed}-{event}.json",
        {
            "eventType": event,
            "eventTime": now.isoformat(),
            "producer": "https://github.com/hqvinh2210-stack/K5-L3L4-Track2-DAY28-BLUE-Capstone-Lab",
            "schemaURL": "https://openlineage.io/spec/2-0-2/OpenLineage.json#/$defs/RunEvent",
            "run": {"runId": str(performed), "facets": {}},
            "job": {"namespace": "vin-day28", "name": step, "facets": {}},
            "inputs": [{"namespace": "vin-day28", "name": name, "facets": {}} for name in inputs],
            "outputs": [
                {
                    "namespace": "vin-day28",
                    "name": name,
                    "facets": {},
                    "outputFacets": {
                        "outputStatistics": {
                            "_producer": "https://openlineage.io/",
                            "_schemaURL": "https://openlineage.io/spec/facets/1-0-0/OutputStatisticsOutputDatasetFacet.json",
                            "rowCount": rows_by_output.get(name, 0),
                        }
                    }
                    if event == "COMPLETE"
                    else {},
                }
                for name in outputs
            ],
        },
    )
