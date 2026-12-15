import os
from collections.abc import Iterable
from datetime import UTC, datetime

import psycopg
import pyarrow.compute as pc

from services.pipeline import gold, silver
from services.pipeline.storage import Lake
from shared.contracts.gold import AccountFacts
from shared.contracts.pipeline import Publication

LATEST = "manifests/latest.json"
FACT_FIELDS = tuple(AccountFacts.model_fields)[:-1]


def sync_serving(rows: Iterable[AccountFacts]) -> None:
    with (
        psycopg.connect(
            host=os.getenv("PGHOST", "postgres"),
            dbname="capstone",
            user="ingest",
            password=os.environ["INGEST_DB_PASSWORD"],
            connect_timeout=5,
        ) as conn,
        conn.cursor() as cursor,
    ):
        cursor.execute("CREATE TEMP TABLE next_features (LIKE serving.account_features)")
        with cursor.copy("COPY next_features FROM STDIN") as copy:
            for row in rows:
                copy.write_row(tuple(row.model_dump().values()))
        cursor.execute("""
                INSERT INTO serving.account_features
                SELECT * FROM next_features
                ON CONFLICT (account_id) DO UPDATE
                   SET credit_vnd = EXCLUDED.credit_vnd, confirmed_count = EXCLUDED.confirmed_count,
                       confirmed_total_vnd = EXCLUDED.confirmed_total_vnd,
                       open_request_count = EXCLUDED.open_request_count,
                       gold_version = EXCLUDED.gold_version
            """)
        cursor.execute("""
                DELETE FROM serving.account_features old
                WHERE NOT EXISTS (SELECT 1 FROM next_features new WHERE new.account_id=old.account_id)
            """)


def publication(lake: Lake) -> Publication:
    manifest = lake.get(LATEST)
    if manifest is None:
        raise LookupError("Gold has not been published")
    return Publication.model_validate(manifest)


def publish(lake: Lake) -> tuple[bool, int]:
    staged = lake.get(gold.STATE)
    latest_silver = lake.get(silver.STATE)
    if (
        staged is None
        or latest_silver is None
        or (staged["bronze_version"] != latest_silver["bronze_version"])
    ):
        raise LookupError("Gold has not been staged for this Silver snapshot")
    previous = lake.get(LATEST)
    if previous is not None and all(previous[key] == staged[key] for key in staged):
        return False, 0
    account_version = int(str(staged["gold_version"]))
    bronze_version = int(str(staged["bronze_version"]))
    facts = lake.read("gold/account_facts", account_version).select(FACT_FIELDS)
    now = datetime.now(UTC)
    source_ms = pc.max(lake.read("bronze/cdc", bronze_version)["source_ms"]).as_py()
    manifest = Publication.model_validate(
        {
            **staged,
            "published_at": now.isoformat()
            if previous is None
            or any(previous[key] != staged[key] for key in ("gold_version", "region_version"))
            else previous["published_at"],
            "cdc_delay": max(0.0, now.timestamp() - source_ms / 1000),
        }
    )
    sync_serving(
        AccountFacts.model_validate(row | {"gold_version": account_version})
        for row in facts.to_pylist()
    )
    # Postgres is committed first. API readers always use the manifest and pinned Delta versions.
    # A retry reconciles serving if the object write failed after the DB commit.
    lake.put(LATEST, manifest.model_dump(mode="json"))
    return True, len(facts)
