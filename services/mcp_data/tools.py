import os
from typing import Annotated, Literal

import psycopg
from mcp.server.fastmcp.exceptions import ToolError
from psycopg import sql
from psycopg.rows import dict_row
from pydantic import Field

from services.mcp_data.pipeline_client import fetch, fetch_facts
from shared.role_a.mcp_server import (
    ALL,
    GENERAL,
    Authentication,
    authorize_tool,
    complete,
    server,
)

mcp = server("mcp-data")
AccountId = Annotated[str, Field(pattern=r"^C-[0-9]+$")]
Limit = Annotated[int, Field(ge=1, le=100)]
CATALOG = {
    "crm.accounts": "Vietnamese customer accounts and current credit limits in VND.",
    "erp.orders": "Orders and status per account. Analyst/admin only.",
    "erp.credit_requests": "Credit requests and approval status. Analyst/admin only.",
    "account_facts": "Published credit, confirmed and paid order totals, and submitted requests.",
    "region_summary": "Published sums by region.",
}


def read_table(
    schema: str, table: str, columns: tuple[str, ...], filters: dict[str, str | None], limit: int
) -> list[dict[str, object]]:
    predicates = [(name, value) for name, value in filters.items() if value is not None]
    condition = (
        (
            sql.SQL(" WHERE ")
            + sql.SQL(" AND ").join(
                sql.SQL("{} = %s").format(sql.Identifier(name)) for name, _ in predicates
            )
        )
        if predicates
        else sql.SQL("")
    )
    query = sql.SQL("SELECT {} FROM {}{} ORDER BY id LIMIT %s").format(
        sql.SQL(", ").join(map(sql.Identifier, columns)),
        sql.Identifier(schema, table),
        condition,
    )
    with psycopg.connect(
        host=os.getenv("PGHOST", "postgres"),
        dbname="capstone",
        user="mcp_reader",
        password=os.environ["READ_DB_PASSWORD"],
        row_factory=dict_row,
        connect_timeout=5,
    ) as conn:
        conn.read_only = True
        return conn.execute(query, [value for _, value in predicates] + [limit]).fetchall()


@mcp.tool()
def describe_dataset(name: str | None = None) -> dict[str, str]:
    """Describe available datasets and their meanings. Optional exact dataset name. All roles; read only."""
    authorize_tool("describe_dataset", ALL)
    if name is not None and name not in CATALOG:
        raise ToolError("Unknown dataset")
    complete("describe_dataset")
    return CATALOG if name is None else {name: CATALOG[name]}


@mcp.tool()
def read_crm(
    account_id: AccountId | None = None,
    region: str | None = None,
    segment: Literal["sme", "mid", "enterprise"] | None = None,
    limit: Limit = 20,
) -> list[dict[str, object]]:
    """Read customer name, region and current credit_vnd. Optional filters and limit 1–100. Viewer/analyst/admin. Empty list if no match. No writes."""
    authorize_tool("read_crm", GENERAL)
    rows = read_table(
        "crm",
        "accounts",
        ("id", "display_name", "region", "segment", "status", "credit_vnd", "updated_at"),
        {"id": account_id, "region": region, "segment": segment},
        limit,
    )
    complete("read_crm")
    return rows


@mcp.tool()
def read_erp(
    account_id: AccountId | None = None,
    kind: Literal["orders", "credit_requests"] = "orders",
    status: str | None = None,
    limit: Limit = 20,
) -> list[dict[str, object]]:
    """Read orders or existing credit requests by customer and optional status. Limit 1–100. Analyst/admin only. Empty list for no match. No writes."""
    authorize_tool("read_erp", {"analyst", "admin"})
    allowed = (
        ("draft", "confirmed", "paid")
        if kind == "orders"
        else ("submitted", "approved", "rejected")
    )
    if status is not None and status not in allowed:
        raise ToolError("Status does not match the requested ERP dataset")
    columns = ("id", "account_id", "status", "updated_at") + (
        ("amount_vnd",) if kind == "orders" else ("requested_vnd", "reason")
    )
    rows = read_table("erp", kind, columns, {"account_id": account_id, "status": status}, limit)
    complete("read_erp")
    return rows


@mcp.tool()
def query_gold(
    view: Literal["account_facts", "region_summary"] = "account_facts",
    account_id: AccountId | None = None,
) -> dict[str, object]:
    """Read published Gold with rows and gold_version. Use account_facts for customer revenue in VND, region_summary for regional totals. Viewer/analyst/admin. Missing publication or account returns an error. No writes."""
    authorize_tool("query_gold", GENERAL)
    if view == "region_summary" and account_id is not None:
        raise ToolError("account_id applies only to account_facts")
    if account_id is not None:
        row = fetch_facts(account_id)
        result = {"gold_version": row.gold_version, "rows": [row.model_dump(mode="json")]}
    else:
        response = fetch("/gold/" + view)
        if not isinstance(response, dict):
            raise ToolError("Unexpected Gold response")
        result = response
    complete("query_gold")
    return result


@mcp.tool()
def get_lineage(limit: Limit = 20) -> list[dict[str, object]]:
    """Read recent OpenLineage events for the data pipeline. Limit 1–100. Viewer/analyst/admin. No writes."""
    authorize_tool("get_lineage", GENERAL)
    result = fetch(f"/lineage/events?limit={limit}")
    if not isinstance(result, list):
        raise ToolError("Unexpected lineage response")
    complete("get_lineage")
    return result


app = mcp.streamable_http_app()
app.add_middleware(Authentication)
