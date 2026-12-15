"""Exercise a running data stack with a disposable CRM account and publish via HTTP."""

import os
import secrets
import subprocess
import time
from datetime import UTC, datetime
from urllib.error import HTTPError

from scripts.init_env import ROOT, read_env
from scripts.lab import COMPOSE
from scripts.verify import request

BASE = "http://127.0.0.1:28116"


def sql(statement: str) -> None:
    subprocess.run(
        [
            *COMPOSE,
            "exec",
            "-T",
            "postgres",
            "psql",
            "-Xq",
            "-v",
            "ON_ERROR_STOP=1",
            "-d",
            "capstone",
            "-U",
            "day28",
        ],
        check=True,
        input=statement,
        encoding="utf-8",
    )


def smoke() -> None:
    token = (read_env(ROOT / ".env") | os.environ)["PIPELINE_TOKEN"]
    account = "C-" + str(secrets.randbelow(1_000_000_000) + 10_000)
    run_id = f"role-a-smoke-{account}"
    print(f"{datetime.now(UTC).isoformat()} {run_id}", flush=True)

    def step(name: str) -> dict[str, object]:
        return request(BASE + "/steps/" + name, token, {"airflow_run_id": run_id})

    def collect() -> None:
        for _ in range(40):
            if step("bronze")["changed"]:
                step("silver")
                return
            time.sleep(1)
        raise TimeoutError("No new/unpublished CDC event reached Bronze")

    def publish_valid() -> int:
        for name in ("contract", "gold", "publish"):
            step(name)
        return request(BASE + "/publication", token)["gold_version"]

    try:
        sql(f"""
            INSERT INTO crm.accounts(id, display_name, region, segment, status, credit_vnd)
            VALUES ('{account}', 'Công ty kiểm thử CP3', 'Tây Bắc', 'sme', 'active', 7000000)
        """)
        collect()
        version = publish_valid()
        assert request(BASE + "/facts/" + account, token)["credit_vnd"] == 7_000_000
        before = request(BASE + "/tables", token)["bronze/cdc"]
        assert not step("bronze")["changed"] and not step("bronze")["changed"]
        assert request(BASE + "/tables", token)["bronze/cdc"] == before
        print(
            f"Insert + publish Gold {version}; two replays kept Bronze at {before['rows']} rows",
            flush=True,
        )
        sql(f"UPDATE crm.accounts SET credit_vnd=401000000,updated_at=now() WHERE id='{account}'")
        collect()
        try:
            step("contract")
        except HTTPError as error:
            assert error.code == 422
        else:
            raise AssertionError("Contract accepted credit above SME cap")
        assert request(BASE + "/publication", token)["gold_version"] == version
        print("Invalid SME credit returned 422; published Gold unchanged", flush=True)
        sql(f"UPDATE crm.accounts SET credit_vnd=13000000,updated_at=now() WHERE id='{account}'")
        collect()
        fixed = publish_valid()
        assert fixed > version
        assert request(BASE + "/facts/" + account, token)["credit_vnd"] == 13_000_000
        sql(f"DELETE FROM crm.accounts WHERE id='{account}'")
        collect()
        deleted = publish_valid()
        assert deleted > fixed
        try:
            request(BASE + "/facts/" + account, token)
        except HTTPError as error:
            assert error.code == 404
        else:
            raise AssertionError("Deleted account still appears in Gold")
        print(
            f"Fixed and republished Gold {fixed}; deleted account absent at Gold {deleted}",
            flush=True,
        )
    finally:
        sql(f"DELETE FROM crm.accounts WHERE id='{account}'")


if __name__ == "__main__":
    smoke()
