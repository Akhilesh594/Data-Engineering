"""Full Northwind snapshots for the small learning dataset. Not CDC/ELT."""
from contextlib import closing
import hashlib
import json
import logging
import os
import re

import psycopg2
from psycopg2 import sql
from psycopg2.extensions import parse_dsn
from psycopg2.extras import execute_values

TABLES = {
    'customers': ('customer_id',),
    'products': ('product_id',),
    'orders': ('order_id',),
    'order_details': ('order_id', 'product_id'),
}
SCHEMA = 'raw_northwind'
TYPE_PATTERN = re.compile(r'(smallint|integer|bigint|real|double precision|date|text|boolean|character varying\(\d+\)|character\(\d+\)|numeric(?:\(\d+,\d+\))?)\Z')


def fingerprint(rows):
    data = json.dumps(rows, default=str, ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(data.encode('utf-8')).hexdigest()


def column_definitions(cursor, schema_name, table_name):
    cursor.execute('''SELECT a.attname, pg_catalog.format_type(a.atttypid, a.atttypmod)
        FROM pg_catalog.pg_attribute a
        JOIN pg_catalog.pg_class c ON c.oid = a.attrelid
        JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = %s AND c.relname = %s
          AND a.attnum > 0 AND NOT a.attisdropped
        ORDER BY a.attnum''', (schema_name, table_name))
    return cursor.fetchall()


def validate_relationships(cursor):
    for child, parent, key in (
        ('orders', 'customers', 'customer_id'),
        ('order_details', 'orders', 'order_id'),
        ('order_details', 'products', 'product_id'),
    ):
        cursor.execute(sql.SQL('''SELECT COUNT(*) FROM {} c
            LEFT JOIN {} p ON c.{} = p.{}
            WHERE c.{} IS NOT NULL AND p.{} IS NULL''').format(
                sql.Identifier(SCHEMA, child), sql.Identifier(SCHEMA, parent),
                *[sql.Identifier(key) for _ in range(4)]))
        count = cursor.fetchone()[0]
        if count:
            raise ValueError(f'{child}.{key}: {count} references have no {parent} row')


def load_snapshot(pipeline_run_id):
    # Reuse host/user settings, selecting the separate Northwind database.
    # Never log DSNs because they contain local credentials.
    source_config = parse_dsn(os.environ['SOURCE_DSN'])
    source_config['dbname'] = 'northwind'
    result = {'run_id': pipeline_run_id, 'tables': {}}
    with closing(psycopg2.connect(**source_config, connect_timeout=15)) as source:
        source.set_session(isolation_level='REPEATABLE READ', readonly=True)
        with source, closing(psycopg2.connect(os.environ['WAREHOUSE_DSN'], connect_timeout=15)) as target:
            with target, source.cursor() as src, target.cursor() as dst:
                # Serialize this loader even when a manual CLI run overlaps a DAG run.
                dst.execute("SELECT pg_advisory_xact_lock(hashtext('de01_northwind_snapshot'))")
                dst.execute(sql.SQL('CREATE SCHEMA IF NOT EXISTS {}').format(sql.Identifier(SCHEMA)))
                dst.execute('CREATE SCHEMA IF NOT EXISTS audit')
                dst.execute('''CREATE TABLE IF NOT EXISTS audit.northwind_runs (
                    run_id text NOT NULL, table_name text NOT NULL,
                    row_count integer NOT NULL, content_sha256 text NOT NULL,
                    loaded_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY(run_id, table_name))''')
                for table_name, keys in TABLES.items():
                    columns = column_definitions(src, 'public', table_name)
                    if not columns or any(not TYPE_PATTERN.fullmatch(kind) for _, kind in columns):
                        raise ValueError(f'{table_name}: missing table or unsupported source column type')
                    order_by = sql.SQL(', ').join(map(sql.Identifier, keys))
                    src.execute(sql.SQL('SELECT * FROM {} ORDER BY {}').format(
                        sql.Identifier('public', table_name), order_by))
                    rows = src.fetchall()
                    if not rows:
                        raise ValueError(f'{table_name}: empty snapshot rejected')
                    key_indexes = [next(i for i, col in enumerate(columns) if col[0] == key) for key in keys]
                    key_values = [tuple(row[i] for i in key_indexes) for row in rows]
                    if any(None in key for key in key_values) or len(set(key_values)) != len(rows):
                        raise ValueError(f'{table_name}: null or duplicate primary key')
                    definitions = [sql.SQL('{} {}').format(sql.Identifier(name), sql.SQL(kind))
                                   for name, kind in columns]
                    definitions.append(sql.SQL('PRIMARY KEY ({})').format(order_by))
                    destination = sql.Identifier(SCHEMA, table_name)
                    dst.execute(sql.SQL('CREATE TABLE IF NOT EXISTS {} ({})').format(
                        destination, sql.SQL(', ').join(definitions)))
                    if column_definitions(dst, SCHEMA, table_name) != columns:
                        raise ValueError(f'{table_name}: schema drift; stopped before committing any table')
                    dst.execute(sql.SQL('DELETE FROM {}').format(destination))
                    insert = sql.SQL('INSERT INTO {} ({}) VALUES %s').format(destination,
                        sql.SQL(', ').join(sql.Identifier(name) for name, _ in columns))
                    execute_values(dst, insert.as_string(target), rows, page_size=500)
                    dst.execute(sql.SQL('SELECT * FROM {} ORDER BY {}').format(destination, order_by))
                    copied = dst.fetchall()
                    if copied != rows:
                        raise ValueError(f'{table_name}: copied values differ from source snapshot')
                    digest = fingerprint(copied)
                    dst.execute('''INSERT INTO audit.northwind_runs(run_id, table_name, row_count, content_sha256)
                        VALUES (%s, %s, %s, %s) ON CONFLICT(run_id, table_name) DO UPDATE SET
                        row_count = EXCLUDED.row_count, content_sha256 = EXCLUDED.content_sha256,
                        loaded_at = CURRENT_TIMESTAMP''', (pipeline_run_id, table_name, len(rows), digest))
                    result['tables'][table_name] = {'rows': len(rows), 'sha256': digest}
                # Quality checks happen before commit, so a failure rolls back ALL four tables.
                validate_relationships(dst)
    logging.info('Committed Northwind snapshot: %s', json.dumps(result))
    return result


def verify_snapshot(pipeline_run_id):
    with closing(psycopg2.connect(os.environ['WAREHOUSE_DSN'], connect_timeout=15)) as conn:
        conn.set_session(isolation_level='REPEATABLE READ', readonly=True)
        with conn, conn.cursor() as cur:
            cur.execute('SELECT table_name, row_count, content_sha256 FROM audit.northwind_runs WHERE run_id = %s',
                        (pipeline_run_id,))
            receipts = {name: (count, digest) for name, count, digest in cur.fetchall()}
            if set(receipts) != set(TABLES):
                raise ValueError('Missing Northwind load receipts for this run')
            for name, keys in TABLES.items():
                cur.execute(sql.SQL('SELECT * FROM {} ORDER BY {}').format(sql.Identifier(SCHEMA, name),
                    sql.SQL(', ').join(map(sql.Identifier, keys))))
                rows = cur.fetchall()
                if (len(rows), fingerprint(rows)) != receipts[name]:
                    raise ValueError(f'{name}: warehouse differs from the committed run snapshot')
            validate_relationships(cur)
    return {'status': 'passed', 'run_id': pipeline_run_id,
            'counts': {name: receipt[0] for name, receipt in receipts.items()}}
