from datetime import timedelta

import pendulum
from airflow.sdk import dag, task


@dag(
    dag_id='de01_ingestion',
    description='Database + CSV + API snapshots, quality gate, SQL learning preview',
    start_date=pendulum.datetime(2026, 11, 17, tz='Asia/Kolkata'),
    schedule='0 9 * * *',
    catchup=False,
    max_active_runs=1,
    dagrun_timeout=timedelta(minutes=15),
    default_args={'retries': 2, 'retry_delay': timedelta(seconds=30)},
    tags=['DE-01', 'milestone-1'],
)
def ingestion():
    # Imports inside tasks avoid database or network work during DAG discovery.
    @task
    def initialize():
        from pipeline.ingest import initialize as run
        run()

    @task
    def database(pipeline_run_id):
        from pipeline.ingest import load_accounts
        return load_accounts(pipeline_run_id)

    @task
    def csv_file(pipeline_run_id):
        from pipeline.ingest import load_csv
        return load_csv(pipeline_run_id)

    @task
    def rest_api(pipeline_run_id):
        from pipeline.ingest import load_api
        return load_api(pipeline_run_id)

    @task(retries=0)
    def quality_gate(pipeline_run_id):
        from pipeline.ingest import check_quality
        return check_quality(pipeline_run_id)

    @task
    def sql_preview():
        from pipeline.ingest import publish_preview
        return publish_preview()

    setup = initialize()
    extracts = [database('{{ run_id }}'), csv_file('{{ run_id }}'), rest_api('{{ run_id }}')]
    gate = quality_gate('{{ run_id }}')
    setup >> extracts
    for extract in extracts:
        extract >> gate
    gate >> sql_preview()


ingestion()

