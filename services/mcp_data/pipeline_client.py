import os

import httpx
from mcp.server.fastmcp.exceptions import ToolError

from shared.contracts.gold import AccountFacts

JsonObject = dict[str, object]


def fetch(path: str) -> JsonObject | list[JsonObject]:
    base = os.getenv("PIPELINE_URL", "http://pipeline:8000")
    try:
        response = httpx.get(
            base + path,
            headers={
                "Authorization": f"Bearer {os.environ['PIPELINE_TOKEN']}",
            },
            timeout=30,
        )
        response.raise_for_status()
    except httpx.HTTPStatusError as error:
        if error.response.status_code == 404:
            raise ToolError("No published Gold record found") from None
        raise ToolError("Pipeline could not return the requested data") from None
    except httpx.RequestError:
        raise ToolError("Pipeline is unavailable") from None
    return response.json()


def fetch_facts(account_id: str) -> AccountFacts:
    return AccountFacts.model_validate(fetch("/facts/" + account_id))
