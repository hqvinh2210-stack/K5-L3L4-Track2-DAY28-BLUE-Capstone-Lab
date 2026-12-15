import os

import requests
from airflow.exceptions import AirflowFailException
from airflow.operators.python import get_current_context


def step(name: str) -> bool:
    response = requests.post(
        f"http://pipeline:8000/steps/{name}",
        headers={"Authorization": f"Bearer {os.environ['PIPELINE_TOKEN']}"},
        json={"airflow_run_id": get_current_context()["run_id"]},
        timeout=180,
    )
    if response.status_code == 422:
        raise AirflowFailException(f"{name} rejected the snapshot; see contracts/ and quarantine/")
    response.raise_for_status()
    return response.json()["changed"]
