import unittest
from pipeline.airflow_dbt import assert_build_passed, assert_connector_running, run_directory


class Contracts(unittest.TestCase):
    def test_connector_without_tasks_rejected(self):
        with self.assertRaises(ValueError):
            assert_connector_running({'connector': {'state': 'RUNNING'}, 'tasks': []})

    def test_failed_task_rejected(self):
        with self.assertRaises(ValueError):
            assert_connector_running({'connector': {'state': 'RUNNING'}, 'tasks': [{'state': 'FAILED'}]})

    def test_healthy_connector_accepted(self):
        assert_connector_running({'connector': {'state': 'RUNNING'}, 'tasks': [{'state': 'RUNNING'}]})

    def test_empty_and_skipped_build_rejected(self):
        for results in ([], [{'unique_id': 'model.example', 'status': 'skipped'}],
                        [{'unique_id': 'test.example', 'status': 'fail'}]):
            with self.assertRaises(ValueError):
                assert_build_passed({'results': results})

    def test_successful_build_accepted(self):
        self.assertEqual(assert_build_passed({'results': [{'status': 'success'}, {'status': 'pass'}]}), 2)

    def test_run_id_cannot_escape_evidence_directory(self):
        self.assertEqual(run_directory('../../outside').parent.as_posix(), '/opt/airflow/de01_dbt_runs')


if __name__ == '__main__':
    unittest.main()
