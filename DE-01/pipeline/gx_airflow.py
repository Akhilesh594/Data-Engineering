import json
import os
import subprocess

from pipeline.airflow_dbt import run_directory


def run_gate(pipeline_run_id, fixture='live'):
    if fixture not in {'live', 'invalid'}:
        raise ValueError('gx_fixture must be live or invalid')
    directory = run_directory(pipeline_run_id) / 'gx'
    directory.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.pop('PYTHONPATH', None)
    env['GE_USAGE_STATS'] = 'false'
    process = subprocess.run([
        '/opt/de01-gx/bin/python', '/opt/airflow/project/pipeline/gx_gate.py',
        '--output', str(directory), '--fixture', fixture,
    ], env=env, timeout=120, check=False)
    report_path = directory / 'gx_validation.json'
    report = json.loads(report_path.read_text(encoding='utf-8')) if report_path.exists() else {}
    if process.returncode or not report.get('success'):
        raise ValueError(f"Great Expectations gate FAILED: {report.get('failed_count', 'unknown')} checks; evidence={directory}")
    return {'success': True, 'checks': report['expectation_count'],
            'fixture': fixture, 'evidence': str(directory)}
