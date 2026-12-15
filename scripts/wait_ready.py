import json
import subprocess
import time


def wait_ready(compose: list[str], expected: set[str], timeout: int = 420) -> None:
    deadline = time.monotonic() + timeout
    pending = expected
    while time.monotonic() < deadline:
        output = subprocess.check_output([*compose, "ps", "-a", "--format", "json"], text=True)
        if not output.strip():
            rows = []
        elif output.lstrip().startswith("["):
            rows = json.loads(output)
        else:
            rows = [json.loads(line) for line in output.splitlines()]
        ready = set()
        for row in rows:
            service = row["Service"]
            if service == "register-cdc" and row["State"] == "exited":
                if row["ExitCode"] != 0:
                    raise RuntimeError("register-cdc failed; inspect Compose logs")
                ready.add(service)
            elif row["State"] == "running" and row.get("Health", "") in ("", "healthy"):
                ready.add(service)
        pending = expected - ready
        if not pending:
            return
        time.sleep(3)
    raise TimeoutError("Services not ready: " + ", ".join(sorted(pending)))
