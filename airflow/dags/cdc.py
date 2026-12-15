from datetime import UTC, datetime, timedelta

from airflow.operators.python import PythonOperator, ShortCircuitOperator
from day28_client import step

from airflow import DAG

with DAG(
    dag_id="day28_cdc",
    start_date=datetime(2025, 1, 1, tzinfo=UTC),
    schedule="* * * * *",
    catchup=False,
    max_active_runs=1,
    is_paused_upon_creation=False,
    default_args={"retries": 2, "retry_delay": timedelta(seconds=15)},
):
    bronze = ShortCircuitOperator(task_id="cdc_to_bronze", python_callable=step, op_args=["bronze"])
    silver = PythonOperator(task_id="bronze_to_silver", python_callable=step, op_args=["silver"])
    contract = PythonOperator(task_id="contract_check", python_callable=step, op_args=["contract"])
    gold = PythonOperator(task_id="silver_to_gold", python_callable=step, op_args=["gold"])
    publish = PythonOperator(task_id="publish", python_callable=step, op_args=["publish"])
    bronze >> silver >> contract >> gold >> publish
