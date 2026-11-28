from datetime import timedelta

import pendulum
from airflow.sdk import dag, task, get_current_context


@dag(
    dag_id='de01_northwind',
    description='Northwind batch snapshot with atomic quality checks and warehouse reconciliation',
    schedule=None,
    start_date=pendulum.datetime(2026, 11, 17, tz='Asia/Kolkata'),
    catchup=False,
    max_active_runs=1,
    dagrun_timeout=timedelta(minutes=10),
    default_args={'retries': 1, 'retry_delay': timedelta(seconds=20)},
    tags=['DE-01', 'northwind', 'milestone-2'],
)
def northwind():
    @task
    def load_raw_snapshot():
        from pipeline.northwind import load_snapshot
        return load_snapshot(get_current_context()['run_id'])

    @task(retries=0)
    def reconcile_warehouse():
        from pipeline.northwind import verify_snapshot
        return verify_snapshot(get_current_context()['run_id'])

    load_raw_snapshot() >> reconcile_warehouse()


northwind()
