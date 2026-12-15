import os
from datetime import UTC, datetime, timedelta

from airflow.operators.python import PythonOperator, ShortCircuitOperator
from day28_client import step

from airflow import DAG

with DAG(
    dag_id="day28_documents",
    start_date=datetime(2025, 1, 1, tzinfo=UTC),
    schedule="*/10 * * * *" if os.getenv("PIPELINE_LITELLM_KEY") else None,
    catchup=False,
    max_active_runs=1,
    is_paused_upon_creation=False,
    default_args={"retries": 2, "retry_delay": timedelta(seconds=15)},
):
    bronze = ShortCircuitOperator(
        task_id="docs_bronze", python_callable=step, op_args=["docs_bronze"]
    )
    silver = PythonOperator(task_id="docs_silver", python_callable=step, op_args=["docs_silver"])
    contract = PythonOperator(
        task_id="docs_contract", python_callable=step, op_args=["docs_contract"]
    )
    embed = PythonOperator(task_id="docs_embed", python_callable=step, op_args=["docs_embed"])
    bronze >> silver >> contract >> embed
