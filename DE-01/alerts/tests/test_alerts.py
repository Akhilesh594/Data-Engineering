import unittest
from pipeline.alerting import deliver, make_event


class AlertContracts(unittest.TestCase):
    def test_deadline_dictionary_context(self):
        event = make_event('deadline', {'dag_run': {'dag_id': 'demo', 'dag_run_id': 'run-1'},
                                      'deadline': {'deadline_time': '2026-11-25T09:30:00Z'}})
        self.assertEqual(event['run_id'], 'run-1')
        self.assertIn('09:30:00', event['deadline'])

    def test_missing_context_does_not_send_unidentified_alert(self):
        with self.assertRaises(ValueError):
            make_event('deadline', {})

    def test_dry_run_does_not_send(self):
        self.assertEqual(deliver({'mode': 'dry_run'}, {'kind': 'test'}), 'recorded_only')

    def test_incomplete_email_rejected(self):
        with self.assertRaises(ValueError):
            deliver({'mode': 'email'}, {'kind': 'test'})

    def test_non_slack_destination_rejected(self):
        with self.assertRaises(ValueError):
            deliver({'mode': 'slack', 'slack': {'webhook_url': 'http://example.com'}}, {'kind': 'test'})


if __name__ == '__main__':
    unittest.main()
