import json
import os
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

URL = "http://connect:8083/connectors/day28-postgres"


def request(path: str, payload: dict[str, str] | None = None) -> dict[str, object]:
    body = json.dumps(payload).encode() if payload is not None else None
    with urlopen(
        Request(
            URL + path,
            data=body,
            headers={"Content-Type": "application/json"},
            method="PUT" if body else "GET",
        ),
        timeout=15,
    ) as response:
        return json.load(response)


def main() -> None:
    config = json.loads(Path(__file__).with_name("connector.json").read_text())
    config["database.password"] = os.environ["CDC_PASSWORD"]
    for _ in range(40):
        try:
            try:
                existing = request("/config")
            except HTTPError as error:
                if error.code != 404:
                    raise
                existing = {}
            if any(existing.get(key) != value for key, value in config.items()):
                request("/config", config)
            break
        except HTTPError as error:
            if error.code not in (409, 500, 502, 503, 504):
                raise SystemExit(f"Connector registration failed (HTTP {error.code})") from None
        except (URLError, TimeoutError):
            pass
        time.sleep(3)
    else:
        raise SystemExit("Connect did not accept the connector configuration in time")

    for _ in range(60):
        try:
            status = request("/status")
            tasks = status.get("tasks", [])
            if (
                status["connector"]["state"] == "RUNNING"
                and tasks
                and all(task["state"] == "RUNNING" for task in tasks)
            ):
                print("day28-postgres connector and task RUNNING")
                return
        except (URLError, TimeoutError):
            pass
        time.sleep(3)
    raise SystemExit("Connector/task did not reach RUNNING; inspect Connect logs locally")


if __name__ == "__main__":
    main()
