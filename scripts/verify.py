import argparse
import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from scripts.init_env import ROOT, read_env


def request(
    url: str,
    token: str | None = None,
    body: dict[str, object] | None = None,
    *,
    authorization: str | None = None,
    headers: dict[str, str] | None = None,
    timeout: float | None = None,
):
    data = None if body is None else json.dumps(body).encode()
    request_headers = {"Content-Type": "application/json"} | (headers or {})
    if token is not None or authorization is not None:
        request_headers["Authorization"] = authorization or f"Bearer {token}"
    with urlopen(
        Request(url, data=data, headers=request_headers),
        timeout=timeout if timeout is not None else (120 if data else 25),
    ) as result:
        raw = result.read().decode()
        return json.loads(raw) if "json" in result.headers.get("Content-Type", "") else raw


def verify(a_only: bool) -> None:
    values = read_env(ROOT / ".env") | os.environ
    pipeline = "http://127.0.0.1:28116"
    token = values["PIPELINE_TOKEN"]
    assert request(pipeline + "/health")["status"] == "ok"
    assert (
        request(
            "http://127.0.0.1:28107/collections", headers={"api-key": values["QDRANT_API_KEY"]}
        )["status"]
        == "ok"
    )
    try:
        request("http://127.0.0.1:28107/collections")
    except HTTPError as error:
        assert error.code in (401, 403)
    else:
        raise AssertionError("Qdrant accepted a request without credentials")
    print("Core: pipeline healthy, Qdrant enforces API key")
    connect = request("http://127.0.0.1:28115/connectors/day28-postgres/status")
    assert connect["connector"]["state"] == "RUNNING"
    assert connect["tasks"] and all(task["state"] == "RUNNING" for task in connect["tasks"])
    tables = request(pipeline + "/tables", token)
    for name, minimum in (("accounts", 200), ("orders", 2_000), ("credit_requests", 300)):
        assert tables[f"silver/{name}"]["rows"] >= minimum, tables
    print("CDC: connector RUNNING and Silver contains the initial snapshot")
    publication = request(pipeline + "/publication", token)
    assert (
        request(pipeline + "/gold/account_facts", token)["gold_version"]
        == publication["gold_version"]
    )
    assert any(
        item["job"]["name"] == "publish" and item["eventType"] == "COMPLETE"
        for item in request(pipeline + "/lineage/events?limit=100", token)
    )
    print(
        f"Lakehouse: published Gold version {publication['gold_version']} and publish lineage exist"
    )
    targets = request("http://127.0.0.1:28106/api/v1/targets")["data"]["activeTargets"]
    required = {"pipeline", "mcp-read", "qdrant", "prometheus"}
    up = sum(row["health"] == "up" for row in targets if row["labels"]["job"] in required)
    assert up == 5, [(row["labels"]["instance"], row["health"]) for row in targets]
    if not a_only:
        assert len(targets) == 10 and all(row["health"] == "up" for row in targets)
        info = request(
            "http://127.0.0.1:28107/collections/docs", headers={"api-key": values["QDRANT_API_KEY"]}
        )["result"]
        assert info["points_count"] >= 40 and info["config"]["params"]["vectors"]["size"] == 384
    print(f"Prometheus: {sum(row['health'] == 'up' for row in targets)}/{len(targets)} targets up")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--a-only", choices=("0", "1"), default="0")
    verify(parser.parse_args().a_only == "1")
