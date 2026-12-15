from typing import Literal

from pydantic import Field

from shared.contracts.base import Contract

Step = Literal[
    "bronze",
    "silver",
    "contract",
    "gold",
    "publish",
    "docs_bronze",
    "docs_silver",
    "docs_contract",
    "docs_embed",
]


class StepRequest(Contract):
    airflow_run_id: str = Field(min_length=1, max_length=512)


class StepResult(Contract):
    changed: bool
    rows: int = Field(default=0, ge=0)


class Publication(Contract):
    gold_version: int
    region_version: int
    bronze_version: int
    published_at: str
    cdc_delay: float


class SilverSnapshot(Contract):
    bronze_version: int
    versions: dict[str, int]
