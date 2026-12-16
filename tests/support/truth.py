import json
import subprocess

COMPOSE = ["docker", "compose", "-f", "compose.yaml", "-f", "compose.data.yaml"]


def sql_json(query: str) -> list[dict[str, object]]:
    command = [
        *COMPOSE,
        "exec",
        "-T",
        "postgres",
        "psql",
        "-XqAt",
        "-v",
        "ON_ERROR_STOP=1",
        "-U",
        "day28",
        "-d",
        "capstone",
    ]
    output = subprocess.run(
        command,
        input=f"SELECT coalesce(json_agg(q), '[]'::json) FROM ({query}) AS q;",
        capture_output=True,
        encoding="utf-8",
        check=True,
        timeout=60,
    ).stdout
    return json.loads(output)


def example_account() -> dict[str, object]:
    return sql_json("""
        SELECT a.id, a.display_name, a.region, a.credit_vnd FROM crm.accounts a
        WHERE a.credit_vnd > 0 AND EXISTS (
            SELECT 1 FROM erp.orders o WHERE o.account_id=a.id AND o.status IN ('confirmed','paid')
        )
        ORDER BY a.id LIMIT 1
    """)[0]


def order_truth(account_id: str) -> list[dict[str, object]]:
    import re

    if not re.fullmatch(r"C-[0-9]+", account_id):
        raise ValueError("Unexpected account ID")
    return sql_json(f"""
        SELECT id, amount_vnd, status FROM erp.orders WHERE account_id='{account_id}' ORDER BY id
    """)


def credit_request_count() -> int:
    row = sql_json("SELECT count(*) AS total FROM erp.credit_requests")[0]
    return int(str(row["total"]))
