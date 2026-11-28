"""Run the existing dbt project from Airflow without Docker socket access."""
from contextlib import closing
import hashlib
import json
import logging
import os
from pathlib import Path
import shutil
import subprocess
from urllib.request import urlopen

import psycopg2
from psycopg2.extensions import parse_dsn
from psycopg2.extras import Json

PROJECT = Path('/opt/airflow/project/dbt')
RUNS = Path('/opt/airflow/de01_dbt_runs')
DBT = '/opt/de01-dbt/bin/dbt'


def assert_connector_running(status):
    if status.get('connector', {}).get('state') != 'RUNNING':
        raise ValueError('Debezium connector is not RUNNING')
    tasks = status.get('tasks', [])
    if not tasks or any(task.get('state') != 'RUNNING' for task in tasks):
        raise ValueError('Debezium has no running task, or at least one task is not RUNNING')


def assert_build_passed(report):
    results = report.get('results', [])
    if not results:
        raise ValueError('dbt produced no build results')
    failures = [(item.get('unique_id'), item.get('status')) for item in results
                if item.get('status') not in {'success', 'pass'}]
    if failures:
        raise ValueError(f'dbt build did not fully pass: {failures}')
    return len(results)


def run_directory(pipeline_run_id):
    # Run IDs are never used as shell text or path components.
    return RUNS / hashlib.sha256(pipeline_run_id.encode('utf-8')).hexdigest()[:24]


def dbt_environment():
    config = parse_dsn(os.environ['WAREHOUSE_DSN'])
    env = dict(os.environ)
    env.pop('PYTHONPATH', None)
    env.update(DBT_HOST=config['host'], DBT_USER=config['user'],
               DBT_PASSWORD=config['password'], DBT_DATABASE=config['dbname'],
               DBT_PORT=config.get('port', '5432'),
               DBT_SEND_ANONYMOUS_USAGE_STATS='false', DBT_USE_COLORS='false')
    return env


def run_dbt(directory, *arguments):
    logging.info('Running isolated dbt command: %s', ' '.join(arguments))
    subprocess.run([DBT, *arguments, '--project-dir', str(directory),
                    '--profiles-dir', str(directory)],
                   cwd=directory, env=dbt_environment(), check=True, timeout=600)


def check_ready():
    with urlopen('http://debezium:8083/connectors/de01-northwind-cdc/status', timeout=15) as response:
        assert_connector_running(json.load(response))
    with closing(psycopg2.connect(os.environ['WAREHOUSE_DSN'], connect_timeout=15)) as conn:
        with conn, conn.cursor() as cur:
            cur.execute('SELECT source_table, COUNT(*) FROM cdc_northwind.current_rows GROUP BY source_table')
            counts = dict(cur.fetchall())
            required = {'customers', 'products', 'orders', 'order_details'}
            if not required.issubset(counts) or any(counts[t] <= 0 for t in required):
                raise ValueError(f'Required CDC tables are missing or empty: {counts}')
    return counts


def build_and_test(pipeline_run_id):
    destination = run_directory(pipeline_run_id)
    destination.mkdir(parents=True, exist_ok=True)
    # Keep partial logs/target on retry, but refresh source model files.
    shutil.copytree(PROJECT, destination, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('target', 'logs', '.user.yml', '__pycache__'))
    (destination / 'airflow_run.json').write_text(json.dumps({'run_id': pipeline_run_id}), encoding='utf-8')
    # The same DB advisory lock protects all invocations of this Airflow helper.
    # The manual PowerShell runner does not take it; do not overlap manual builds.
    with closing(psycopg2.connect(os.environ['WAREHOUSE_DSN'], connect_timeout=15)) as lock:
        with lock, lock.cursor() as cur:
            cur.execute("SELECT pg_try_advisory_xact_lock(hashtext('de01_airflow_dbt_build'))")
            if not cur.fetchone()[0]:
                raise RuntimeError('Another Airflow dbt build is active')
            run_dbt(destination, 'build')
    report = json.loads((destination / 'target/run_results.json').read_text(encoding='utf-8'))
    count = assert_build_passed(report)
    shutil.copyfile(destination / 'target/run_results.json', destination / 'build_run_results.json')
    shutil.copyfile(destination / 'target/manifest.json', destination / 'build_manifest.json')
    return {'result_count': count, 'evidence_directory': str(destination)}


def generate_docs(pipeline_run_id):
    destination = run_directory(pipeline_run_id)
    # A cleared docs task must not masquerade as a successful build.
    assert_build_passed(json.loads((destination / 'build_run_results.json').read_text(encoding='utf-8')))
    run_dbt(destination, 'docs', 'generate')
    if not (destination / 'target/catalog.json').is_file():
        raise RuntimeError('dbt docs did not produce a catalog')
    return {'catalog': str(destination / 'target/catalog.json')}


def verify_marts(pipeline_run_id):
    destination = run_directory(pipeline_run_id)
    build_report = json.loads((destination / 'build_run_results.json').read_text(encoding='utf-8'))
    assert_build_passed(build_report)
    if not (destination / 'target/catalog.json').is_file():
        raise RuntimeError('Missing documentation catalog')
    with closing(psycopg2.connect(os.environ['WAREHOUSE_DSN'], connect_timeout=15)) as conn:
        conn.set_session(isolation_level='REPEATABLE READ')
        with conn, conn.cursor() as cur:
            # Prove counts and amounts against the current joined source model.
            cur.execute('''SELECT COUNT(*), COUNT(DISTINCT order_id),
                COALESCE(SUM(net_sales_amount),0) FROM de01_marts.fact_sales''')
            fact = cur.fetchone()
            cur.execute('''SELECT COUNT(*), COUNT(DISTINCT order_id),
                COALESCE(SUM(net_sales_amount),0) FROM de01_intermediate.int_order_lines''')
            if fact != cur.fetchone():
                raise ValueError('Fact reconciliation failed; CDC may have changed during the build')
            cur.execute('SELECT COALESCE(SUM(net_sales_amount),0) FROM de01_marts.monthly_sales')
            if cur.fetchone()[0] != fact[2]:
                raise ValueError('Monthly summary does not reconcile with the fact')
            summary = {'order_lines': fact[0], 'orders': fact[1],
                       'net_sales_amount': str(fact[2]),
                       'dbt_invocation_id': build_report['metadata']['invocation_id'],
                       'evidence_directory': str(destination)}
            cur.execute('''CREATE TABLE IF NOT EXISTS audit.airflow_dbt_runs (
                run_id text PRIMARY KEY, summary jsonb NOT NULL,
                completed_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP)''')
            cur.execute('''INSERT INTO audit.airflow_dbt_runs(run_id,summary) VALUES (%s,%s)
                ON CONFLICT(run_id) DO UPDATE SET summary=EXCLUDED.summary,
                completed_at=CURRENT_TIMESTAMP''', (pipeline_run_id, Json(summary)))
    (destination / 'verification.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    logging.info('Verified dbt marts: %s', json.dumps(summary))
    return summary
