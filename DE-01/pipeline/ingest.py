"""Small, replay-safe snapshot loaders. These are batch loads, not CDC."""
import argparse
from contextlib import contextmanager
import csv
import json
import os
from pathlib import Path
from urllib.request import urlopen

import psycopg2
from psycopg2 import sql
from psycopg2.extras import Json, execute_values

ROOT = Path(os.environ.get('DE01_PROJECT_DIR', Path(__file__).resolve().parents[1]))
API_URL = 'https://jsonplaceholder.typicode.com/users'


@contextmanager
def database(dsn):
    conn = psycopg2.connect(dsn, connect_timeout=15)
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def warehouse():
    return database(os.environ['WAREHOUSE_DSN'])


def initialize():
    with warehouse() as conn:
        with conn.cursor() as cur:
            cur.execute((ROOT / 'sql/warehouse_init.sql').read_text(encoding='utf-8'))


def replace_snapshot(table, columns, rows, run_id):
    """Replace one raw snapshot and record its receipt in the SAME transaction.

    Only project-owned table names below reach this function. SQL identifiers
    are quoted independently of values. Failed inserts roll back the delete.
    An empty upstream result fails instead of silently erasing a good snapshot.
    """
    if not rows:
        raise ValueError(f'{table}: empty source snapshot; warehouse unchanged')
    with warehouse() as conn:
        with conn.cursor() as cur:
            target = sql.Identifier('raw', table)
            cur.execute(sql.SQL('DELETE FROM {}').format(target))
            statement = sql.SQL('INSERT INTO {} ({}) VALUES %s').format(
                target, sql.SQL(', ').join(map(sql.Identifier, columns)))
            execute_values(cur, statement.as_string(conn), rows, page_size=500)
            cur.execute('''INSERT INTO audit.ingestion_runs(run_id, source_name, row_count)
                VALUES (%s, %s, %s) ON CONFLICT(run_id, source_name) DO UPDATE
                SET row_count = EXCLUDED.row_count, loaded_at = CURRENT_TIMESTAMP''',
                (run_id, table, len(rows)))
    return {'source': table, 'rows': len(rows), 'run_id': run_id}


def load_accounts(run_id):
    with database(os.environ['SOURCE_DSN']) as conn:
        with conn.cursor() as cur:
            cur.execute('SELECT account_id, plan, updated_at FROM public.accounts ORDER BY account_id')
            rows = cur.fetchall()
    return replace_snapshot('accounts', ['account_id', 'plan', 'updated_at'], rows, run_id)


def load_csv(run_id):
    with (ROOT / 'data/account_regions.csv').open(newline='', encoding='utf-8-sig') as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != ['account_id', 'region']:
            raise ValueError('CSV header changed: expected account_id,region')
        rows = [(int(row['account_id']), row['region']) for row in reader]
    return replace_snapshot('account_regions', ['account_id', 'region'], rows, run_id)


def load_api(run_id):
    # No fallback to fabricated data: network/schema failures fail the task.
    with urlopen(API_URL, timeout=30) as response:
        payload = json.load(response)
    if not isinstance(payload, list) or not payload:
        raise ValueError('API must return a nonempty JSON array')
    if any(not isinstance(row, dict) or type(row.get('id')) is not int for row in payload):
        raise ValueError('API schema changed: every user must have an integer id')
    rows = [(row['id'], Json(row)) for row in payload]
    return replace_snapshot('api_users', ['user_id', 'payload'], rows, run_id)


def check_quality(run_id):
    with warehouse() as conn:
        with conn.cursor() as cur:
            cur.execute('SELECT source_name, row_count FROM audit.ingestion_runs WHERE run_id = %s', (run_id,))
            receipts = dict(cur.fetchall())
            expected = {'accounts', 'api_users', 'account_regions'}
            if set(receipts) != expected or any(n <= 0 for n in receipts.values()):
                raise ValueError(f'Missing/empty ingestion receipts for this run: {receipts}')
            for name in expected:
                cur.execute(sql.SQL('SELECT COUNT(*) FROM {}').format(sql.Identifier('raw', name)))
                if cur.fetchone()[0] != receipts[name]:
                    raise ValueError(f'{name}: raw count does not match this run receipt')
            cur.execute((ROOT / 'sql/quality.sql').read_text(encoding='utf-8'))
            checks = dict(cur.fetchall())
            failures = {name: n for name, n in checks.items() if n != 0}
            if failures:
                raise ValueError(f'Quality gate FAILED; downstream task blocked: {failures}')
    return {'run_id': run_id, 'checks': checks, 'status': 'passed'}


def publish_preview():
    with warehouse() as conn:
        with conn.cursor() as cur:
            cur.execute((ROOT / 'sql/preview.sql').read_text(encoding='utf-8'))
            cur.execute('SELECT * FROM preview.account_directory ORDER BY account_id')
            rows = cur.fetchall()
    return {'rows': len(rows), 'sample': rows[:3]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run-id', required=True)
    args = parser.parse_args()
    initialize()
    for loader in (load_accounts, load_csv, load_api):
        print(json.dumps(loader(args.run_id)))
    print(json.dumps(check_quality(args.run_id)))
    print(json.dumps(publish_preview()))


if __name__ == '__main__':
    main()
