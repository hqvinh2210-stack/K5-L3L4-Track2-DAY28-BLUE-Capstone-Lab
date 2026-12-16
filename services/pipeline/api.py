import logging
import os
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from hmac import compare_digest
from threading import RLock
from typing import Annotated

import pyarrow.compute as pc
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, generate_latest

from services.pipeline import bronze, checks, documents, gold, lineage, publish, silver
from services.pipeline.storage import JsonObject, Lake
from shared.contracts.gold import AccountFacts, RegionFacts
from shared.contracts.pipeline import Publication, Step, StepRequest, StepResult
from shared.role_a.knowledge import qdrant

STEPS = Counter("day28_pipeline_steps_total", "Pipeline step calls", ["step", "outcome"])
GOLD = Gauge("day28_pipeline_gold_version", "Published account facts Delta version")
PUBLISHED = Gauge("day28_pipeline_published_seconds", "UTC timestamp of the last Gold publication")
DELAY = Gauge("day28_pipeline_cdc_delay_seconds", "CDC age at publication")
BRONZE_HEARTBEAT = Gauge(
    "day28_pipeline_bronze_success_timestamp_seconds", "Last successful Bronze call"
)
LOCK = RLock()
LOGGER = logging.getLogger(__name__)
LAKE: Lake


def update_metrics(current: Publication) -> None:
    GOLD.set(current.gold_version)
    PUBLISHED.set(datetime.fromisoformat(current.published_at).timestamp())
    DELAY.set(current.cdc_delay)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    global LAKE
    LAKE = Lake()
    LAKE.initialize()
    BRONZE_HEARTBEAT.set_to_current_time()
    for step in lineage.IO:
        for outcome in ("ok", "failed", "error"):
            STEPS.labels(step, outcome)
    try:
        update_metrics(publish.publication(LAKE))
    except LookupError:
        pass
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


def authorize(authorization: Annotated[str, Header()] = "") -> None:
    if not compare_digest(
        authorization.encode(), f"Bearer {os.environ['PIPELINE_TOKEN']}".encode()
    ):
        raise HTTPException(401, "Invalid pipeline credentials", {"WWW-Authenticate": "Bearer"})


@app.get("/health")
def health() -> dict[str, str]:
    client = qdrant()
    try:
        client.get_collections()
    except Exception as error:
        raise HTTPException(503, "Qdrant unavailable") from error
    finally:
        client.close()
    return {"status": "ok"}


def execute(step: Step) -> tuple[bool, dict[str, int]]:
    if step == "bronze":
        result = bronze.consume(LAKE)
        return result.changed, {"bronze/cdc": result.rows}
    if step == "silver":
        return silver.build(LAKE)
    if step == "contract":
        return False, {"contracts/cdc": checks.check_cdc(LAKE)}
    if step == "gold":
        return gold.build(LAKE)
    if step == "publish":
        changed, total = publish.publish(LAKE)
        update_metrics(publish.publication(LAKE))
        return changed, {"serving.account_features": total, "manifests/latest.json": int(changed)}
    if step == "docs_bronze":
        changed, total = documents.bronze(LAKE)
        return changed, {"bronze/documents": total}
    if step == "docs_silver":
        changed, total = documents.silver(LAKE)
        return changed, {"silver/documents": total}
    if step == "docs_contract":
        _, valid = documents.validate(LAKE)
        return False, {"contracts/documents": len(valid)}
    changed, total = documents.index(LAKE)
    return changed, {"qdrant:docs": total}


@app.post("/steps/{step}", dependencies=[Depends(authorize)], response_model=StepResult)
def run_step(step: Step, body: StepRequest) -> StepResult | JSONResponse:
    with LOCK:
        lineage.record(LAKE, body.airflow_run_id, step, "START", {})
        try:
            changed, counts = execute(step)
        except checks.ContractViolation as error:
            STEPS.labels(step, "failed").inc()
            lineage.record(LAKE, body.airflow_run_id, step, "FAIL", {})
            return JSONResponse({"message": str(error), "failed": error.failed}, status_code=422)
        except LookupError as error:
            STEPS.labels(step, "error").inc()
            lineage.record(LAKE, body.airflow_run_id, step, "FAIL", {})
            raise HTTPException(409, "Previous step has not produced a valid snapshot") from error
        except Exception as error:  # noqa: BLE001 - keep backend exception details inside the service
            STEPS.labels(step, "error").inc()
            lineage.record(LAKE, body.airflow_run_id, step, "FAIL", {})
            LOGGER.error("Pipeline step %s failed (%s)", step, type(error).__name__)
            raise HTTPException(502, "Pipeline step failed") from None
        lineage.record(LAKE, body.airflow_run_id, step, "COMPLETE", counts)
        STEPS.labels(step, "ok").inc()
        if step == "bronze":
            BRONZE_HEARTBEAT.set(time.time())
        return StepResult(changed=changed, rows=sum(counts.values()))


@app.get("/publication", dependencies=[Depends(authorize)])
def publication() -> Publication:
    try:
        return publish.publication(LAKE)
    except LookupError as error:
        raise HTTPException(404, "Gold has not been published") from error


def published_accounts(account_id: str | None = None) -> tuple[int, list[AccountFacts]]:
    version = publication().gold_version
    table = LAKE.read("gold/account_facts", version)
    if account_id is not None:
        table = table.filter(pc.equal(table["account_id"], account_id))
    rows = [
        AccountFacts.model_validate(row | {"gold_version": version})
        for row in table.select(publish.FACT_FIELDS).to_pylist()
    ]
    return version, rows


@app.get("/facts/{account_id}", dependencies=[Depends(authorize)])
def facts(account_id: str) -> AccountFacts:
    _, rows = published_accounts(account_id)
    if not rows:
        raise HTTPException(404, "Account not in published Gold")
    return rows[0]


@app.get("/gold/account_facts", dependencies=[Depends(authorize)])
def account_facts() -> dict[str, int | list[AccountFacts]]:
    version, rows = published_accounts()
    return {"gold_version": version, "rows": rows}


@app.get("/gold/region_summary", dependencies=[Depends(authorize)])
def regions() -> dict[str, int | list[RegionFacts]]:
    current = publication()
    table = LAKE.read("gold/region_summary", current.region_version)
    return {
        "gold_version": current.gold_version,
        "rows": [
            RegionFacts.model_validate(row | {"gold_version": current.gold_version})
            for row in table.to_pylist()
        ],
    }


@app.get("/tables", dependencies=[Depends(authorize)])
def tables() -> dict[str, dict[str, int]]:
    names = (
        "bronze/cdc",
        "bronze/documents",
        "silver/accounts",
        "silver/orders",
        "silver/credit_requests",
        "silver/documents",
        "gold/account_facts",
        "gold/region_summary",
    )
    result = {}
    for name in names:
        table = LAKE.delta(name)
        if table is not None:
            result[name] = {
                "version": table.version(),
                "rows": table.to_pyarrow_dataset().count_rows(),
            }
    return result


@app.get("/lineage/events", dependencies=[Depends(authorize)])
def events(limit: Annotated[int, Query(ge=1, le=100)] = 20) -> list[JsonObject]:
    return [
        row
        for name in sorted(LAKE.keys("lineage/"), reverse=True)[:limit]
        if (row := LAKE.get(name)) is not None
    ]


@app.get("/metrics", dependencies=[Depends(authorize)])
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
