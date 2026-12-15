from datetime import UTC, datetime
from pathlib import Path

import duckdb
import yaml

from services.pipeline import silver
from services.pipeline.storage import Lake


class ContractViolation(Exception):
    def __init__(self, failed: list[dict[str, str | int]]) -> None:
        super().__init__("Data contract failed")
        self.failed = failed


def check_cdc(lake: Lake) -> int:
    state = silver.snapshot(lake)
    source = state.bronze_version
    spec = yaml.safe_load(Path("data_contracts/silver.yaml").read_text(encoding="utf-8"))
    failed = []
    with duckdb.connect(config={"threads": 2, "memory_limit": "512MB"}) as db:
        for name, version in state.versions.items():
            db.register(name, lake.read(f"silver/{name}", version))
        for check in spec["checks"]:
            result = db.execute(check["sql"]).fetchone()
            if result is None:
                raise ValueError("Contract query did not return a count")
            count = result[0]
            if count:
                failed.append({"id": check["id"], "violations": count})
    report = {
        "bronze_version": source,
        "checked_at": datetime.now(UTC).isoformat(),
        "checks": len(spec["checks"]),
        "failed": failed,
    }
    lake.put(f"contracts/cdc/{source}.json", report)
    if failed:
        lake.put(f"quarantine/contracts/{source}.json", report)
        lake.put("state/blocked.json", {"bronze_version": source})
        raise ContractViolation(failed)
    return len(spec["checks"])
