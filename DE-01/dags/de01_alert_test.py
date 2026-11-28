from datetime import timedelta
import time

import pendulum
from airflow.sdk import dag, task, get_current_context, Param
from airflow.sdk.definitions.deadline import AsyncCallback, DeadlineAlert, DeadlineReference
from pipeline.alerting import deadline_callback, task_failure


@dag(
    dag_id='de01_alert_test',
    description='Isolated notification acceptance test; does not read or mutate business data',
    schedule=None,
    start_date=pendulum.datetime(2026, 11, 25, tz='Asia/Kolkata'),
    catchup=False,
    max_active_runs=1,
    dagrun_timeout=timedelta(minutes=3),
    params={'alert_test_mode': Param('failure', type='string', enum=['failure', 'deadline'])},
    default_args={'retries': 0, 'on_failure_callback': task_failure},
    deadline=DeadlineAlert(reference=DeadlineReference.DAGRUN_QUEUED_AT,
                           interval=timedelta(seconds=15),
                           callback=AsyncCallback(deadline_callback)),
    tags=['DE-01', 'alerts', 'test-only'],
)
def alert_test():
    @task(execution_timeout=timedelta(minutes=2))
    def exercise_notification():
        mode = get_current_context()['params']['alert_test_mode']
        if mode == 'failure':
            raise RuntimeError('Intentional DE-01 failure notification test')
        if mode == 'deadline':
            time.sleep(45)
            return 'Intentional 15-second deadline exceeded; task completed normally'
        raise ValueError('Unknown alert_test_mode')
    exercise_notification()


alert_test()
