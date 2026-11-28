"""Run inside the Airflow container after a successful demo run.

These checks use an isolated temporary raw table for loader mutations, plus a
rolled-back transaction for the quality SQL. They do not change source data.
"""
import unittest
from uuid import uuid4

import psycopg2
from psycopg2 import sql

from pipeline.ingest import ROOT, check_quality, initialize, replace_snapshot, warehouse


class SnapshotReliabilityTests(unittest.TestCase):
    def setUp(self):
        initialize()
        self.table = 'test_snapshot_' + uuid4().hex
        self.run_id = 'test-' + uuid4().hex
        with warehouse() as conn:
            with conn.cursor() as cur:
                cur.execute(sql.SQL('CREATE TABLE {} (id integer PRIMARY KEY, value text)').format(
                    sql.Identifier('raw', self.table)))

    def tearDown(self):
        with warehouse() as conn:
            with conn.cursor() as cur:
                cur.execute(sql.SQL('DROP TABLE {}').format(sql.Identifier('raw', self.table)))
                cur.execute('DELETE FROM audit.ingestion_runs WHERE run_id = %s', (self.run_id,))

    def read_rows(self):
        with warehouse() as conn:
            with conn.cursor() as cur:
                cur.execute(sql.SQL('SELECT id, value FROM {} ORDER BY id').format(
                    sql.Identifier('raw', self.table)))
                return cur.fetchall()

    def test_retry_does_not_duplicate_and_snapshot_removes_deleted_rows(self):
        replace_snapshot(self.table, ['id', 'value'], [(1, 'a'), (2, 'b')], self.run_id)
        replace_snapshot(self.table, ['id', 'value'], [(1, 'a'), (2, 'b')], self.run_id)
        self.assertEqual(self.read_rows(), [(1, 'a'), (2, 'b')])
        replace_snapshot(self.table, ['id', 'value'], [(1, 'changed')], self.run_id)
        self.assertEqual(self.read_rows(), [(1, 'changed')])

    def test_failed_insert_preserves_previous_snapshot_and_receipt(self):
        replace_snapshot(self.table, ['id', 'value'], [(1, 'good')], self.run_id)
        with self.assertRaises(psycopg2.Error):
            replace_snapshot(self.table, ['id', 'value'], [(2, 'x'), (2, 'duplicate')], self.run_id)
        self.assertEqual(self.read_rows(), [(1, 'good')])
        with warehouse() as conn:
            with conn.cursor() as cur:
                cur.execute('SELECT row_count FROM audit.ingestion_runs WHERE run_id = %s AND source_name = %s',
                            (self.run_id, self.table))
                self.assertEqual(cur.fetchone()[0], 1)

    def test_empty_response_does_not_erase_good_data(self):
        replace_snapshot(self.table, ['id', 'value'], [(1, 'good')], self.run_id)
        with self.assertRaises(ValueError):
            replace_snapshot(self.table, ['id', 'value'], [], self.run_id)
        self.assertEqual(self.read_rows(), [(1, 'good')])


class QualityTests(unittest.TestCase):
    def test_missing_run_receipts_rejected(self):
        with self.assertRaisesRegex(ValueError, 'ingestion receipts'):
            check_quality('missing-' + uuid4().hex)

    def test_duplicate_key_detected_before_join(self):
        with warehouse() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute('SELECT COUNT(*) FROM raw.accounts')
                    self.assertGreater(cur.fetchone()[0], 0, 'Run the demo DAG before integration tests')
                    cur.execute('INSERT INTO raw.accounts(account_id, plan, updated_at) SELECT account_id, plan, updated_at FROM raw.accounts LIMIT 1')
                    cur.execute((ROOT / 'sql/quality.sql').read_text(encoding='utf-8'))
                    self.assertGreater(dict(cur.fetchall())['duplicate_accounts'], 0)
            finally:
                conn.rollback()


if __name__ == '__main__':
    unittest.main()
