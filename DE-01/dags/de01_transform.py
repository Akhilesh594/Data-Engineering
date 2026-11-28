from datetime import timedelta

import pendulum
from airflow.sdk import dag, task, get_current_context, Param
from airflow.sdk.definitions.deadline import AsyncCallback, DeadlineAlert, DeadlineReference
from pipeline.alerting import deadline_callback, task_failure


@dag(
    dag_id='de01_transform',
    description='CDC readiness, blocking GX gate, dbt build/tests/docs, mart reconciliation',
    schedule='0 9 * * *',
    params={'gx_fixture': Param('live', type='string', enum=['live', 'invalid'], title='GX fixture')},
    start_date=pendulum.datetime(2026, 11, 25, tz='Asia/Kolkata'),
    catchup=False,
    max_active_runs=1,
    dagrun_timeout=timedelta(minutes=35),
    default_args={'retries': 1, 'retry_delay': timedelta(seconds=30), 'on_failure_callback': task_failure},
    deadline=DeadlineAlert(reference=DeadlineReference.DAGRUN_QUEUED_AT, interval=timedelta(minutes=30), callback=AsyncCallback(deadline_callback)),
    tags=['DE-01', 'dbt', 'GX', 'milestone-6'],
)
def transform():
    @task(execution_timeout=timedelta(minutes=2))
    def check_cdc_ready():
        from pipeline.airflow_dbt import check_ready
        return check_ready()

    @task(retries=0, execution_timeout=timedelta(minutes=3))
    def gx_quality_gate():
        from pipeline.gx_airflow import run_gate
        context = get_current_context()
        fixture = (context['dag_run'].conf or {}).get('gx_fixture', 'live')
        return run_gate(context['run_id'], fixture)

    @task(execution_timeout=timedelta(minutes=12))
    def dbt_build_and_test():
        from pipeline.airflow_dbt import build_and_test
        return build_and_test(get_current_context()['run_id'])

    @task(execution_timeout=timedelta(minutes=12))
    def dbt_docs():
        from pipeline.airflow_dbt import generate_docs
        return generate_docs(get_current_context()['run_id'])

    @task(retries=0, execution_timeout=timedelta(minutes=2))
    def verify_business_marts():
        from pipeline.airflow_dbt import verify_marts
        return verify_marts(get_current_context()['run_id'])

    check_cdc_ready() >> gx_quality_gate() >> dbt_build_and_test() >> dbt_docs() >> verify_business_marts()


transform()



